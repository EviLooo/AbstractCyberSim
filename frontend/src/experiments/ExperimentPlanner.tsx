import {useEffect,useRef,useState} from 'react';
import {ArrowDownToLine,Copy,FlaskConical,Play,Plus,Square,Trash2,Upload} from 'lucide-react';
import {api,downloadJson} from '../api';
import type {EpisodeConfig} from '../types';
import type {EpisodeSchema,SettingsProfile} from '../EpisodeSettings';
import BenchmarkResults from './BenchmarkResults';
import TestEditor from './TestEditor';
import {newTest} from './types';
import type {Plan,Queue,Results} from './types';
import './planner.css';

const DRAFT_KEY='abstractcybersim.planner.v1';
const QUEUE_KEY='abstractcybersim.planner.queue.v1';
type Preview={job_count:number;team_token_upper_bound:number;jobs:unknown[];planner_spec:Plan};
function initialPlan(config:EpisodeConfig):Plan {
  try {const saved=JSON.parse(localStorage.getItem(DRAFT_KEY)??'null');if(saved?.schema_version==='planner_v1'&&saved.tests?.length)return saved;}catch{/* Start with the current environment if no readable draft exists. */}
  return {schema_version:'planner_v1',name:'Organization comparison',tests:[newTest(config,1)],parallelism:1};
}
export default function ExperimentPlanner({initialConfig,profiles,episodeSchema}:{initialConfig:EpisodeConfig;profiles:SettingsProfile[];episodeSchema?:EpisodeSchema}) {
  const [plan,setPlan]=useState(()=>initialPlan(initialConfig));
  const [selected,setSelected]=useState(plan.tests[0].id);
  const [preview,setPreview]=useState<Preview|null>(null);
  const [queue,setQueue]=useState<Queue|null>(null);
  const [results,setResults]=useState<Results|null>(null);
  const [saved,setSaved]=useState<{id:string;name:string;status:string}[]>([]);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [storageError,setStorageError]=useState('');
  const [recordLimit,setRecordLimit]=useState(100);
  const input=useRef<HTMLInputElement>(null);
  const errorRef=useRef<HTMLDivElement>(null);
  const running=queue?.status==='running';
  const test=plan.tests.find(t=>t.id===selected)??plan.tests[0];
  const count=plan.tests.reduce((n,t)=>n+t.repetitions*t.organizations.length,0);
  const finished=queue?.jobs.filter(j=>['completed','excluded'].includes(j.status)).length??0;
  const hasLive=plan.tests.some(t=>t.organizations.some(o=>o.cognition.provider!=='scripted'));
  const estimatedTokens=plan.tests.reduce((n,t)=>n+t.repetitions*t.organizations.reduce((m,o)=>m+(o.cognition.provider==='scripted'?0:o.cognition.max_team_tokens),0),0);

  function rememberQueue(id:string|null) {try {if(id)localStorage.setItem(QUEUE_KEY,id);else localStorage.removeItem(QUEUE_KEY);}catch {setStorageError('Browser storage is unavailable. Export your plan to keep a copy.');}}
  function edit(next:Plan) {setPlan(next);setPreview(null);setQueue(null);setResults(null);rememberQueue(null);}
  async function perform(action:()=>Promise<void>) {
    setBusy(true);setError('');
    try {await action();}catch(e){setError(e instanceof Error?e.message:String(e));requestAnimationFrame(()=>errorRef.current?.focus());}finally{setBusy(false);}
  }
  async function load(id:string) {
    const q=await api<Queue>('/batches/'+id);
    setQueue(q);setPlan(q.planner_spec);setSelected(q.planner_spec.tests[0].id);setPreview(null);rememberQueue(id);
    setResults(await api<Results>('/batches/'+id+'/results'));
  }
  useEffect(()=>{try {localStorage.setItem(DRAFT_KEY,JSON.stringify(plan));}catch {setStorageError('Browser storage is unavailable. Export your plan to keep a copy.');}},[plan]);
  useEffect(()=>{
    let alive=true;
    api<typeof saved>('/batches').then(v=>{if(alive)setSaved(v);}).catch(e=>{if(alive)setError(String(e));});
    let id:string|null=null;try{id=localStorage.getItem(QUEUE_KEY);}catch{/* Draft export remains available. */}
    if(id)api<Queue>('/batches/'+id).then(async q=>{const r=await api<Results>('/batches/'+id+'/results');if(alive){setQueue(q);setResults(r);}}).catch(e=>{if(alive)setError(String(e));});
    return()=>{alive=false;};
  },[]);
  useEffect(()=>{
    if(!running||!queue)return;
    let alive=true;
    let timer:ReturnType<typeof setTimeout>;
    async function refresh() {
      try {
        const q=await api<Queue>('/batches/'+queue!.id);
        const r=await api<Results>('/batches/'+queue!.id+'/results');
        if(!alive)return;
        setQueue(q);setResults(r);
        if(q.status==='running')timer=setTimeout(refresh,1000);
      }catch(e){if(alive){setError(String(e));timer=setTimeout(refresh,3000);}}
    }
    timer=setTimeout(refresh,500);
    return()=>{alive=false;clearTimeout(timer);};
  },[queue?.id,running]);

  async function save() {
    const q=await api<Queue>('/experiment-plans','POST',plan);
    setQueue(q);rememberQueue(q.id);
    setSaved(await api<typeof saved>('/batches'));
    setResults(await api<Results>('/batches/'+q.id+'/results'));
    return q;
  }
  async function run() {
    const q=await save();
    await api('/batches/'+q.id+'/execute','POST',{confirm_execution:true,allow_live:hasLive,max_jobs:q.jobs.length,parallelism:plan.parallelism,technical_retries:0});
    setQueue({...q,status:'running',error:undefined});
  }
  function addTest(copy=false) {
    const added=copy?{...structuredClone(test),id:crypto.randomUUID(),name:`${test.name.slice(0,90)} copy`}:newTest(initialConfig,plan.tests.length+1);
    edit({...plan,tests:[...plan.tests,added]});setSelected(added.id);
  }
  return <div className="experiment-planner"><div className="page-heading"><div className="eyebrow">DESIGN / REPEAT / COMPARE</div><h1>Experiment planner</h1><p>Give different teams the same challenge. Repeat the runs, then compare how they performed.</p></div>
    <div ref={errorRef} tabIndex={-1}>{error&&<p className="error-banner" role="alert">{error}</p>}</div>
    {storageError&&<p role="status">{storageError}</p>}
    <div className="experiment-actions"><label className="field">Saved experiments<select value={queue?.id??''} disabled={busy||running} onChange={e=>{if(e.target.value)perform(()=>load(e.target.value));}}><option value="">Choose a saved experiment</option>{saved.map(q=><option key={q.id} value={q.id}>{q.name} · {q.status} · {q.id.slice(0,8)}</option>)}</select></label><div className="run-buttons"><button className="secondary" disabled={busy} onClick={()=>downloadJson(plan,'experiment-plan.json')}><ArrowDownToLine size={15} aria-hidden="true"/> Export plan</button><button className="secondary" disabled={busy||running} onClick={()=>input.current?.click()}><Upload size={15} aria-hidden="true"/> Import plan</button></div><input ref={input} hidden type="file" accept=".json,application/json" aria-label="Import experiment plan" onChange={e=>{const file=e.target.files?.[0];e.target.value='';if(file)perform(async()=>{const value=JSON.parse(await file.text()) as Plan;const resolved=await api<Preview>('/experiment-plans/preview','POST',value);edit(resolved.planner_spec);setSelected(resolved.planner_spec.tests[0].id);});}}/></div>
    <div className="experiment-workspace"><fieldset className="experiment-builder" disabled={busy||running}><legend className="sr-only">Experiment configuration</legend><label className="field experiment-plan-name">Experiment name<input maxLength={100} value={plan.name} onChange={e=>edit({...plan,name:e.target.value})}/></label>
      <div className="experiment-test-tabs" role="group" aria-label="Tests">{plan.tests.map((t,index)=><button type="button" className={test.id===t.id?'secondary active':'secondary'} key={t.id} aria-pressed={test.id===t.id} onClick={()=>setSelected(t.id)}><span className="mono">{String(index+1).padStart(2,'0')}</span> {t.name}</button>)}<button className="text-button" disabled={plan.tests.length>=100} onClick={()=>addTest()}><Plus size={15} aria-hidden="true"/> Add test</button></div>
      <div className="experiment-test-toolbar"><span>{test.organizations.length} organizations × {test.repetitions} trials</span><div className="run-buttons"><button className="text-button" disabled={plan.tests.length>=100} onClick={()=>addTest(true)}><Copy size={14} aria-hidden="true"/> Duplicate test</button><button className="text-button" disabled={plan.tests.length<=1} onClick={()=>{edit({...plan,tests:plan.tests.filter(t=>t.id!==test.id)});setSelected(plan.tests.find(t=>t.id!==test.id)!.id);}}><Trash2 size={14} aria-hidden="true"/> Remove test</button></div></div>
      <TestEditor key={test.id} test={test} onChange={next=>edit({...plan,tests:plan.tests.map(t=>t.id===next.id?next:t)})} profiles={profiles} episodeSchema={episodeSchema}/>
    </fieldset>
    <aside className="experiment-execution"><span className="eyebrow">EXECUTION PLAN</span><h2>{count.toLocaleString()} episodes</h2><p>{plan.tests.length} tests · same random conditions for each team</p>
      <label className="field experiment-slider">Runs at the same time <output>{plan.parallelism}</output><input aria-label="Runs at the same time" type="range" min={1} max={16} step={1} disabled={busy||running} value={plan.parallelism} onChange={e=>{setPlan({...plan,parallelism:Number(e.target.value)});setPreview(null);}}/></label>
      <p className="field-hint">Up to {plan.parallelism} episodes run at once. Each uses its own simulator instance.</p>
      <div className="experiment-budget"><strong>{estimatedTokens.toLocaleString()}</strong><span>Combined AI token budgets</span></div>
      {hasLive&&<p className="experiment-live-note">Running starts the models you selected. Hosted AI requests may cost money. Token budgets guide when to stop making requests; actual usage can exceed an estimate.</p>}
      <div className="experiment-run-actions"><button className="secondary full" disabled={busy||running} onClick={()=>perform(async()=>setPreview(await api<Preview>('/experiment-plans/preview','POST',plan)))}><FlaskConical size={16} aria-hidden="true"/> Validate plan</button><button className="secondary full" disabled={busy||running} onClick={()=>perform(async()=>{await save();})}>Save without running</button><button className="primary full" disabled={busy||running||count>10000||queue?.status==='completed'} onClick={()=>perform(run)}><Play size={16} aria-hidden="true"/> {busy?'Preparing…':running?'Experiment running':queue?.status==='paused'?'Resume experiment':'Run experiment'}</button>{running&&<button className="secondary full" disabled={busy} onClick={()=>perform(async()=>{await api('/batches/'+queue.id+'/stop','POST');})}><Square size={15} aria-hidden="true"/> Stop experiment</button>}</div>
      {preview&&<div className="experiment-validation"><p role="status">Plan validated: {preview.job_count} episodes. Ready to run.</p><button className="text-button" onClick={()=>downloadJson(preview,'resolved-experiment-jobs.json')}>Export the complete run list and random numbers</button></div>}
      {queue&&<div className="experiment-progress" role="status"><strong>{queue.status} · {finished}/{queue.jobs.length}</strong><progress aria-label="Completed experiment episodes" value={finished} max={queue.jobs.length}/><p>{queue.jobs.filter(j=>j.status==='running').length} running · {queue.jobs.filter(j=>j.status==='pending').length} waiting</p>{queue.error&&<p className="error-text">{queue.error}</p>}</div>}
      <p className="field-hint">Your draft is saved in this browser. Saved experiments and run history stay on this device. Resuming restarts unfinished runs and keeps their earlier attempts.</p>
    </aside></div>
    {queue&&results&&<BenchmarkResults results={results}/>}
    {queue&&<details className="experiment-records"><summary>Individual runs and saved history</summary><div className="experiment-table-scroll"><table><thead><tr><th>Test</th><th>Organization</th><th>Trial</th><th>Status</th><th>Run evidence</th></tr></thead><tbody>{queue.jobs.slice(0,recordLimit).map(j=><tr key={j.job_id}><td>{j.test_name}</td><td>{j.organization_name}</td><td>{j.replicate+1}</td><td>{j.status}{j.attempts.at(-1)?.status==='errored'?' · technical error':''}</td><td>{j.attempts.map(a=><div key={a.id}><a href={`?page=laboratory&run=${a.run_id}`}>{a.status} · {a.run_id.slice(0,8)}</a>{a.error&&<p className="error-text">{a.error}</p>}</div>)}</td></tr>)}</tbody></table></div>{queue.jobs.length>recordLimit&&<button className="secondary" onClick={()=>setRecordLimit(n=>n+100)}>Show 100 more trials ({recordLimit}/{queue.jobs.length})</button>}</details>}
  </div>;
}
