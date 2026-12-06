import {useEffect,useState} from 'react';
import {api} from '../api';
import type {EpisodeConfig} from '../types';
import {newTest} from './types';
import type {Plan,Queue,Results} from './types';

const DRAFT_KEY='abstractcybersim.planner.v1';
const QUEUE_KEY='abstractcybersim.planner.queue.v1';
export type Preview={job_count:number;team_token_upper_bound:number;jobs:unknown[];planner_spec:Plan};
function initialPlan(config:EpisodeConfig):Plan {
  try {const saved=JSON.parse(localStorage.getItem(DRAFT_KEY)??'null');
    if(saved?.schema_version==='planner_v1'&&saved.tests?.length&&saved.tests.every((t:Plan['tests'][number])=>t.environment&&t.organizations?.length>=2))return saved;
  }catch{/* Unreadable drafts are replaced with a fresh configuration. */}
  return {schema_version:'planner_v1',name:'Organization comparison',tests:[newTest(config,1)],parallelism:1};
}
export default function useExperimentPlanner(initialConfig:EpisodeConfig) {
  const [plan,setPlan]=useState(()=>initialPlan(initialConfig));
  const [selected,setSelected]=useState(plan.tests[0].id);
  const [preview,setPreview]=useState<Preview|null>(null);
  const [queue,setQueue]=useState<Queue|null>(null);
  const [results,setResults]=useState<Results|null>(null);
  const [saved,setSaved]=useState<{id:string;name:string;status:string}[]>([]);
  const [busy,setBusy]=useState('');
  const [error,setError]=useState('');
  const [storageError,setStorageError]=useState('');
  const [stopping,setStopping]=useState(false);
  const running=queue?.status==='running';
  const test=plan.tests.find(t=>t.id===selected)??plan.tests[0];
  function rememberQueue(id:string|null) {try {if(id)localStorage.setItem(QUEUE_KEY,id);else localStorage.removeItem(QUEUE_KEY);}catch {setStorageError('Browser storage is unavailable. Export your plan to keep a copy.');}}
  function edit(next:Plan) {if(running)return;setPlan(next);setPreview(null);setQueue(null);setResults(null);rememberQueue(null);}
  async function perform(label:string,action:()=>Promise<void>) {
    setBusy(label);setError('');try {await action();}catch(e){setError(e instanceof Error?e.message:String(e));}finally{setBusy('');}
  }
  async function load(id:string) {
    const [q,r]=await Promise.all([api<Queue>('/batches/'+id),api<Results>('/batches/'+id+'/results')]);
    setQueue(q);setPlan(q.planner_spec);setSelected(q.planner_spec.tests[0].id);setPreview(null);rememberQueue(id);setResults(r);
  }
  useEffect(()=>{try {localStorage.setItem(DRAFT_KEY,JSON.stringify(plan));}catch {setStorageError('Browser storage is unavailable. Export your plan to keep a copy.');}},[plan]);
  useEffect(()=>{
    let alive=true;setBusy('Loading saved experiments');
    async function restore() {
      try {
        const entries=await api<typeof saved>('/batches');if(alive)setSaved(entries);
        let id:string|null=null;try{id=localStorage.getItem(QUEUE_KEY);}catch{/* Export remains available. */}
        if(id){const [q,r]=await Promise.all([api<Queue>('/batches/'+id),api<Results>('/batches/'+id+'/results')]);if(alive){setQueue(q);setResults(r);}}
      }catch(e){if(alive)setError(String(e));}finally{if(alive)setBusy('');}
    }
    void restore();return()=>{alive=false;};
  },[]);
  useEffect(()=>{
    if(!running||!queue)return;
    let alive=true;let timer:ReturnType<typeof setTimeout>;
    async function refresh() {
      try {
        const [q,r]=await Promise.all([api<Queue>('/batches/'+queue!.id),api<Results>('/batches/'+queue!.id+'/results')]);
        if(!alive)return;setQueue(q);setResults(r);
        if(q.status==='running')timer=setTimeout(refresh,1000);else setStopping(false);
      }catch(e){if(alive){setError(String(e));timer=setTimeout(refresh,3000);}}
    }
    timer=setTimeout(refresh,500);return()=>{alive=false;clearTimeout(timer);};
  },[queue?.id,running]);
  async function save() {
    const q=await api<Queue>('/experiment-plans','POST',plan);setQueue(q);rememberQueue(q.id);
    const [entries,r]=await Promise.all([api<typeof saved>('/batches'),api<Results>('/batches/'+q.id+'/results')]);
    setSaved(entries);setResults(r);return q;
  }
  async function run() {
    const q=await save();
    const allowLive=plan.tests.some(t=>t.organizations.some(o=>o.cognition.provider!=='scripted'));
    await api('/batches/'+q.id+'/execute','POST',{confirm_execution:true,allow_live:allowLive,max_jobs:q.jobs.length,parallelism:plan.parallelism,technical_retries:0});
    setQueue({...q,status:'running',error:undefined});setStopping(false);
  }
  async function stop() {if(queue){await api('/batches/'+queue.id+'/stop','POST');setStopping(true);}}
  function addTest(copy=false) {
    const added=copy?{...structuredClone(test),id:crypto.randomUUID(),name:`${test.name.slice(0,90)} copy`}:newTest(initialConfig,plan.tests.length+1);
    edit({...plan,tests:[...plan.tests,added]});setSelected(added.id);
  }
  function removeTest() {if(plan.tests.length<=1)return;const next=plan.tests.filter(t=>t.id!==test.id);edit({...plan,tests:next});setSelected(next[0].id);}
  async function importPlan(file:File) {const input=JSON.parse(await file.text());const resolved=await api<Preview>('/experiment-plans/preview','POST',input);edit(resolved.planner_spec);setSelected(resolved.planner_spec.tests[0].id);}
  async function validate() {setPreview(await api<Preview>('/experiment-plans/preview','POST',plan));}
  function setParallelism(parallelism:number) {if(!running){setPlan({...plan,parallelism});setPreview(null);}}
  return {plan,edit,test,selected,setSelected,preview,queue,results,saved,busy,error,storageError,stopping,running,perform,load,save,run,stop,addTest,removeTest,importPlan,validate,setParallelism};
}
