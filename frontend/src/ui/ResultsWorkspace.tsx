import {useEffect,useState} from 'react';
import type {ReactNode} from 'react';
import {FlaskConical,RefreshCw} from 'lucide-react';
import {api} from '../api';
import {watchRefresh} from '../liveRefresh';
import {displayName} from '../language';
import BenchmarkResults from '../experiments/BenchmarkResults';
import type {Results} from '../experiments/types';

type SavedExperiment={id:string;name:string;status:string;created_at:string};
export default function ResultsWorkspace({children,onPlan}:{children:ReactNode;onPlan:()=>void}) {
  const [experiments,setExperiments]=useState<SavedExperiment[]>([]);
  const [selected,setSelected]=useState('');
  const [results,setResults]=useState<Results|null>(null);
  const [listError,setListError]=useState(false);
  const [resultError,setResultError]=useState(false);
  const [loading,setLoading]=useState(true);
  const [revision,setRevision]=useState(0);
  useEffect(()=>watchRefresh(()=>api<SavedExperiment[]>('/batches'),rows=>{
    if(!Array.isArray(rows)||rows.some(row=>!row?.id||typeof row.status!=='string'))throw new Error('Invalid experiment list');
    setListError(false);
    const sorted=rows.slice().sort((a,b)=>(b.created_at??'').localeCompare(a.created_at??''));
    setExperiments(sorted);setSelected(current=>sorted.some(e=>e.id===current)?current:sorted[0]?.id??'');
    if(!sorted.length){setResultError(false);setLoading(false);setResults(null);}
  },()=>{setListError(true);setLoading(false);},{interval:3000}),[revision]);
  useEffect(()=>{
    if(!selected)return;setLoading(true);setResults(null);setResultError(false);
    return watchRefresh(()=>api<Results>('/batches/'+selected+'/results'),value=>{if(!value)throw new Error('Missing experiment results');setResults(value);setLoading(false);setResultError(false);},()=>{setResultError(true);setResults(null);setLoading(false);});
  },[selected,revision]);
  const failure=listError?'Could not load experiments':resultError?'Could not load results for this experiment':'';
  return <div className="results-workspace">{!!experiments.length&&<div className="results-picker"><label className="field">Experiment<select value={selected} onChange={e=>setSelected(e.target.value)}>{experiments.map(e=><option key={e.id} value={e.id}>{e.name} · {displayName(e.status)} · {e.id.slice(0,6)}</option>)}</select></label><p>Results update automatically. Open Experiments to continue paused runs.</p><button className="secondary" disabled={loading} onClick={()=>setRevision(n=>n+1)}><RefreshCw size={15} aria-hidden="true"/> Refresh</button></div>}
    {failure?<div className="error-banner" role="alert">{failure}. Check the connection and access to saved experiments. <button className="secondary" onClick={()=>setRevision(n=>n+1)}>Retry</button></div>:loading||(!results&&experiments.length>0)?<div className="results-loading" role="status">Loading saved results…</div>:results?<BenchmarkResults results={results}/>:<div className="designed-empty"><FlaskConical size={36} aria-hidden="true"/><h2>No saved experiment results yet</h2><p>Build an experiment and run its teams. Their results will be available here and inside the experiment planner.</p><button className="primary" onClick={onPlan}>Build an experiment</button></div>}
    <details className="individual-comparison"><summary>Compare individual evaluation runs (advanced)</summary><p>This analysis looks for matching environments and conditions. Research runs also need a study setup fixed before execution. For experiments created in the planner, use the comparison above.</p>{children}</details>
  </div>;
}
