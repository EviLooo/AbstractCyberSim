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
  const [error,setError]=useState('');
  const [loading,setLoading]=useState(true);
  const [revision,setRevision]=useState(0);
  useEffect(()=>watchRefresh(()=>api<SavedExperiment[]>('/batches'),rows=>{
    const sorted=rows.sort((a,b)=>(b.created_at??'').localeCompare(a.created_at??''));
    setExperiments(sorted);setSelected(current=>sorted.some(e=>e.id===current)?current:sorted[0]?.id??'');
    if(!sorted.length){setLoading(false);setResults(null);}
  },e=>{setError(String(e));setLoading(false);},{interval:3000}),[]);
  useEffect(()=>{
    if(!selected)return;setLoading(true);setResults(null);setError('');
    return watchRefresh(()=>api<Results>('/batches/'+selected+'/results'),value=>{setResults(value);setLoading(false);setError('');},e=>{setError(String(e));setLoading(false);});
  },[selected,revision]);
  return <div className="results-workspace">{!!experiments.length&&<div className="results-picker"><label className="field">Experiment<select value={selected} onChange={e=>setSelected(e.target.value)}>{experiments.map(e=><option key={e.id} value={e.id}>{e.name} · {displayName(e.status)} · {e.id.slice(0,6)}</option>)}</select></label><p>Results update automatically. Open Experiments to continue paused runs.</p><button className="secondary" disabled={loading} onClick={()=>setRevision(n=>n+1)}><RefreshCw size={15} aria-hidden="true"/> Refresh</button></div>}
    {error&&<p className="error-banner" role="alert">{error}</p>}{loading?<div className="results-loading" role="status">Loading saved results…</div>:results?<BenchmarkResults results={results}/>:<div className="designed-empty"><FlaskConical size={36} aria-hidden="true"/><h2>No saved experiment results yet</h2><p>Build an experiment and run its teams. Their results will be available here and inside the experiment planner.</p><button className="primary" onClick={onPlan}>Build an experiment</button></div>}
    <details className="individual-comparison"><summary>Compare individual evaluation runs (advanced)</summary><p>This analysis looks for matching environments and conditions. Research runs also need a study setup fixed before execution. For experiments created in the planner, use the comparison above.</p>{children}</details>
  </div>;
}
