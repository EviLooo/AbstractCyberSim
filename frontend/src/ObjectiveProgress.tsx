import {agentName} from './language';
import type {Frame} from './types';

export default function ObjectiveProgress({frame,view}:{frame:Frame;view:string}) {
  const actors=Object.keys(frame.private_views).filter(actor=>view==='truth'||actor===view);
  return <section className="r4-objective-progress" aria-label="Worker objectives">
    {!actors.length&&<p>No worker objectives available in this lens.</p>}
    {actors.map(actor=>{
      const state=frame.objective_workers?.[actor],objective=state?.objective;
      return <article key={actor}><h3>{agentName(actor)} <small>{actor}</small></h3>
        {!state?<p>Objective not recorded</p>:<>
          {objective?<p><strong>{objective.goal.replaceAll('_',' ')} · {objective.target}</strong></p>:<p>Waiting for a delivered objective</p>}
          {state.status&&<p>{state.status.replaceAll('_',' ')}</p>}
          <dl><dt>Actions used</dt><dd>{state.steps??'Not recorded'}{objective?.max_steps!=null?` / ${objective.max_steps}`:''}</dd>
            <dt>Deadline</dt><dd>{state.expires_tick!=null?`Step ${state.expires_tick}`:'Not recorded'}</dd></dl>
          {objective&&<><p>{objective.instructions}</p>{objective.completion_criteria&&<p>Completion claim criteria: {objective.completion_criteria}</p>}<p>Scope: {objective.scope.join(', ')||'Not recorded'}</p></>}
          {state.note&&<p>{state.note}</p>}
        </>}
      </article>;
    })}
  </section>;
}
