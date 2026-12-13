import {agentName} from './language';
import type {Frame} from './types';
import {projectNetwork} from './projection';
import {ObjectiveRecordFields,ObjectiveSummary} from './laboratory/ObjectiveSummary';
import {stepLabel} from './laboratory/presentation';

export default function ObjectiveProgress({frame,view}:{frame:Frame;view:string}) {
  const actors=Object.keys(frame.private_views).filter(actor=>view==='truth'||actor===view);
  const map=projectNetwork(frame,view);
  return <section className="r4-objective-progress" aria-label="Worker objectives">
    {!actors.length&&<p>No worker objectives available in this lens.</p>}
    {actors.map(actor=>{
      const state=frame.objective_workers?.[actor],objective=state?.objective;
      return <article key={actor}><h3>{agentName(actor)} <small>{actor}</small></h3>
        {!state?<p>Objective not recorded</p>:<>
          <p><strong><ObjectiveSummary frame={frame} view={view} state={state} map={map}/></strong></p>
          {state.status&&<p>{state.status.replaceAll('_',' ')}</p>}
          <dl><dt>Actions used</dt><dd>{state.steps??'Not recorded'}{objective?.max_steps!=null?` / ${objective.max_steps}`:''}</dd>
            <dt>Deadline</dt><dd>{stepLabel(state.expires_tick)}</dd></dl>
          {objective&&<><p>{objective.instructions}</p>{objective.completion_criteria&&<p>Completion claim criteria: {objective.completion_criteria}</p>}<p>Scope: {objective.scope.join(', ')||'Not recorded'}</p></>}
          {state.note&&<p>{state.note}</p>}
          <details><summary>Saved objective fields</summary><div className="r4-saved-fields"><ObjectiveRecordFields frame={frame} view={view} state={state} map={map}/><small>Saved status: {state.status||'Not recorded'}</small></div></details>
        </>}
      </article>;
    })}
  </section>;
}
