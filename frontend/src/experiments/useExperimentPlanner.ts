import {useEffect,useState} from 'react';
import {api} from '../api';
import {watchRefresh} from '../liveRefresh';
import type {EpisodeConfig} from '../types';
import {newTest} from './types';
import {selectedTestPlan} from './flow';
import type {Plan,Queue,Results} from './types';

const DRAFT_KEY='abstractcybersim.planner.v1';
const QUEUE_KEY='abstractcybersim.planner.queue.v1';
const MAP_KEY='abstractcybersim.planner.testQueues.v1';
type Saved={id:string;name:string;status:string;created_at?:string;planner_spec?:Plan};
export type Preview={job_count:number;team_token_upper_bound:number;jobs:unknown[];planner_spec:Plan};
function readMap():Record<string,string>{try{return JSON.parse(localStorage.getItem(MAP_KEY)??'{}');}catch{return {};}}
function initialPlan(config:EpisodeConfig):Plan {
  try {const saved=JSON.parse(localStorage.getItem(DRAFT_KEY)??'null');
    if(saved?.schema_version==='planner_v1'&&saved.tests?.length&&saved.tests.every((t:Plan['tests'][number])=>t.environment&&t.organizations?.length>=2))return saved;
  }catch{/* Replace an unreadable draft. */}
  return {schema_version:'planner_v1',name:'My tests',tests:[newTest(config,1)],parallelism:1};
}
export default function useExperimentPlanner(initialConfig:EpisodeConfig) {
  const [plan,setPlan]=useState(()=>initialPlan(initialConfig));
  const [selected,setSelected]=useState(plan.tests[0].id);
  const [queueMap,setQueueMap]=useState(readMap);
  const [preview,setPreview]=useState<Preview|null>(null);
  const [queue,setQueue]=useState<Queue|null>(null);
  const [results,setResults]=useState<Results|null>(null);
  const [saved,setSaved]=useState<Saved[]>([]);
  const [busy,setBusy]=useState('');const [error,setError]=useState('');
  const [refreshError,setRefreshError]=useState('');
  const [storageError,setStorageError]=useState('');const [stopping,setStopping]=useState(false);
  const test=plan.tests.find(t=>t.id===selected)??plan.tests[0];
  const jobs=queue?.jobs.filter(j=>j.test_id===test.id)??[];
  const running=queue?.status==='running'&&jobs.some(j=>j.status==='running'||j.status==='pending'&&(!queue.active_test_ids?.length||queue.active_test_ids.includes(test.id)));
  function remember(id:string|null){try{if(id)localStorage.setItem(QUEUE_KEY,id);else localStorage.removeItem(QUEUE_KEY);}catch{setStorageError('Browser storage is unavailable. Export your tests to keep a copy.');}}
  function edit(next:Plan){if(running)return;setPlan(next);setPreview(null);setQueue(null);setResults(null);setQueueMap(current=>Object.fromEntries(Object.entries(current).filter(([id])=>id!==selected)));remember(null);}
  async function perform(label:string,action:()=>Promise<void>){setBusy(label);setError('');try{await action();}catch(e){setError(e instanceof Error?e.message:String(e));}finally{setBusy('');}}
  async function refreshSaved(){const entries=await api<Saved[]>('/batches');setSaved(entries);return entries;}
  async function readQueue(id:string,testId:string){return Promise.all([api<Queue>('/batches/'+id),api<Results>('/batches/'+id+'/results?test_id='+encodeURIComponent(testId))]);}
  async function load(id:string){
    const q=await api<Queue>('/batches/'+id);
    if(!q.planner_spec.tests.length)throw new Error('This saved test has been deleted.');
    const first=q.planner_spec.tests[0].id;
    setPlan(current=>({...current,tests:[...current.tests.filter(t=>!q.planner_spec.tests.some(saved=>saved.id===t.id)),...q.planner_spec.tests]}));setSelected(first);setQueueMap(current=>({...current,...Object.fromEntries(q.planner_spec.tests.map(t=>[t.id,id]))}));
    setQueue(q);setPreview(null);remember(id);setResults(await api<Results>('/batches/'+id+'/results?test_id='+encodeURIComponent(first)));
  }
  useEffect(()=>{try{localStorage.setItem(DRAFT_KEY,JSON.stringify(plan));}catch{setStorageError('Browser storage is unavailable.');}},[plan]);
  useEffect(()=>{try{localStorage.setItem(MAP_KEY,JSON.stringify(queueMap));}catch{setStorageError('Browser storage is unavailable.');}},[queueMap]);
  useEffect(()=>{
    let alive=true;
    async function restore(){try{
      const entries=await api<Saved[]>('/batches');if(alive)setSaved(entries);
      let legacy:string|null=null;try{legacy=localStorage.getItem(QUEUE_KEY);}catch{/* optional cache */}
      if(legacy&&!Object.keys(readMap()).length){
        const q=await api<Queue>('/batches/'+legacy);
        if(alive&&q.planner_spec.tests.length){setPlan(q.planner_spec);setSelected(q.planner_spec.tests[0].id);setQueueMap(Object.fromEntries(q.planner_spec.tests.map(t=>[t.id,legacy!])));}
      }
    }catch(e){if(alive)setError(String(e));}}
    void restore();return()=>{alive=false;};
  },[]);
  const selectedQueueId=queueMap[selected];
  useEffect(()=>{
    setQueue(null);setResults(null);setPreview(null);setStopping(false);setRefreshError('');
    if(!selectedQueueId)return;
    return watchRefresh(()=>readQueue(selectedQueueId,selected),([q,r])=>{
      if(q.status==='deleted'){setQueue(null);setResults(null);setRefreshError('This saved test was deleted.');return;}
      setQueue(q);setResults(r);remember(q.id);setRefreshError('');
      if(q.status!=='running')setStopping(false);
    },e=>setRefreshError(String(e)));
  },[selected,selectedQueueId]);
  useEffect(()=>{const timer=setInterval(()=>{void refreshSaved().catch(()=>{});},4000);return()=>clearInterval(timer);},[]);
  async function save(){
    const scoped=selectedTestPlan(plan,test.id);
    const q=await api<Queue>('/experiment-plans','POST',scoped);
    setQueueMap(current=>({...current,[test.id]:q.id}));setQueue(q);remember(q.id);
    setResults(await api<Results>('/batches/'+q.id+'/results?test_id='+encodeURIComponent(test.id)));
    await refreshSaved();return q;
  }
  async function run(){
    const q=await save();
    if(q.jobs.some(j=>j.test_id!==test.id))throw new Error('Refusing to run jobs outside the selected test.');
    await api('/batches/'+q.id+'/execute','POST',{confirm_execution:true,test_id:test.id,
      allow_live:test.organizations.some(o=>o.cognition.provider!=='scripted'),max_jobs:q.jobs.length,
      parallelism:plan.parallelism,technical_retries:0});
    setQueue({...q,status:'running',active_test_ids:[test.id],error:undefined});setStopping(false);
  }
  async function stop(){if(queue){await api('/batches/'+queue.id+'/stop?test_id='+encodeURIComponent(test.id),'POST');setStopping(true);}}
  function addTest(copy=false){
    const added=copy?{...structuredClone(test),id:crypto.randomUUID(),name:`${test.name.slice(0,90)} copy`}:newTest(initialConfig,plan.tests.length+1);
    setPlan({...plan,tests:[...plan.tests,added]});setSelected(added.id);
  }
  async function removeTest(){
    const target=test.id;const entries=await refreshSaved();
    const ids=new Set(entries.filter(e=>e.planner_spec?.tests.some(t=>t.id===target)).map(e=>e.id));
    if(queue?.jobs.some(j=>j.test_id===target))ids.add(queue.id);
    for(const id of ids){
      await api('/batches/'+id+'/stop?test_id='+encodeURIComponent(target),'POST');
      const deadline=Date.now()+300000;
      while(true){const q=await api<Queue>('/batches/'+id);
        if(!q.jobs.some(j=>j.test_id===target&&j.status==='running'))break;
        if(Date.now()>deadline)throw new Error('This test is still finishing current requests. It is stopped from starting more work; try Delete again shortly.');
        await new Promise(resolve=>setTimeout(resolve,500));
      }
      await api('/batches/'+id+'/tests/'+encodeURIComponent(target),'DELETE');
    }
    const remaining=plan.tests.filter(t=>t.id!==target);const next=remaining.length?remaining:[newTest(initialConfig,1)];
    setPlan({...plan,tests:next});setSelected(next[0].id);setQueue(null);setResults(null);setPreview(null);
    setQueueMap(current=>Object.fromEntries(Object.entries(current).filter(([id])=>id!==target)));remember(null);
    await refreshSaved();
  }
  async function importPlan(file:File){const input=JSON.parse(await file.text());const resolved=await api<Preview>('/experiment-plans/preview','POST',input);edit(resolved.planner_spec);setSelected(resolved.planner_spec.tests[0].id);}
  async function validate(){setPreview(await api<Preview>('/experiment-plans/preview','POST',selectedTestPlan(plan,test.id)));}
  function setParallelism(parallelism:number){if(!running)setPlan({...plan,parallelism});}
  return {plan,edit,test,selected,setSelected,preview,queue,jobs,results,saved,busy,error:error||refreshError,storageError,stopping,running,perform,load,save,run,stop,addTest,removeTest,importPlan,validate,setParallelism};
}
