import {agentName} from './language';
import type {Frame} from './types';

export default function ObjectiveProgress({frame,view}:{frame:Frame;view:string}) {
  const workers=frame.objective_workers;
  if(!workers)return null;
  return <section className="results-panel" aria-label="Worker objectives"><h3>Worker objectives</h3><table><thead><tr><th>Worker</th><th>Objective</th><th>Status</th><th>Actions used</th></tr></thead><tbody>{Object.keys(workers).filter(actor=>view==='truth'||actor===view).map(actor=>{const state=workers[actor];return <tr key={actor}><td>{agentName(actor)} · {actor}</td><td>{state.objective?<><strong>{state.objective.goal.replaceAll('_',' ')} · {state.objective.target}</strong><small>{state.objective.instructions}</small>{state.objective.completion_criteria&&<small>Completion claim criteria: {state.objective.completion_criteria}</small>}<small>Scope: {state.objective.scope.join(', ')} · deadline step {state.expires_tick}</small></>:'Waiting for a delivered objective'}<small>{state.note}</small></td><td>{state.status?.replaceAll('_',' ')}</td><td>{state.steps==null?'—':state.steps}{state.objective?.max_steps!=null?` / ${state.objective.max_steps}`:''}</td></tr>;})}</tbody></table></section>;
}
