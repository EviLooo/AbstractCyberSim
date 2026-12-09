import {agentName} from './language';
import type {Frame} from './types';
import {projectBeliefs} from './beliefProjection';
import {includesActor} from './laboratory/caseScope';

export default function BeliefEvidence({frame,view,focus}:{frame:Frame|null;view:string;focus?:string|null}) {
  if (!frame) return null;
  const selected = projectBeliefs(frame,view).filter(row=>includesActor(row.actor,view,focus));
  if (!selected.length) return null;
  return <section className="environment-evidence belief-evidence"><div className="panel-heading"><h2>Old clues and access changes</h2><span>{view==='truth' ? 'Researcher view of private evidence' : 'This worker only'}</span></div><div className="environment-details">
    <p>An old clue may still be correct. A report from another agent is not automatically confirmed. New clues keep the earlier history. Access-loss and recovery events come from the agent’s own connection status.</p>
    {selected.map(({actor,beliefs})=><details key={actor} open={view!=='truth'}><summary>{agentName(actor)} · {actor} · {beliefs.records.filter(r=>r.stale).length} stale · {beliefs.records.filter(r=>r.conflict).length} conflicting · {beliefs.events.length} access events</summary>
      <div className="belief-table-wrap"><table><thead><tr><th>Observed host / field</th><th>Source</th><th>Observed / received</th><th>Age / status</th></tr></thead><tbody>{beliefs.records.map((r,i)=><tr key={i}><td>{r.host}<small>{r.field}</small></td><td>{agentName(r.origin)} · {r.origin}<small>{r.confirmation}</small></td><td>t{r.observed_tick} / t{r.received_tick}</td><td>{r.age} steps · {r.stale ? 'STALE' : 'RECENT'}{r.conflict ? ' · CONFLICT' : ''}</td></tr>)}</tbody></table></div>
      <h3>Access changes this agent noticed</h3>{beliefs.events.length ? <ul>{beliefs.events.map((e,i)=><li key={i}>t{e.tick} · {e.type.replaceAll('_',' ')} · {e.host}</li>)}</ul> : <p>No access loss or recovery observed.</p>}
      <details><summary>Preserved evidence history ({beliefs.history.length})</summary><pre>{JSON.stringify(beliefs.history,null,2)}</pre></details>
    </details>)}
    {view==='truth' && !focus && <details><summary>Saved environment settings (technical records)</summary><pre>{JSON.stringify(frame.complexity,null,2)}</pre></details>}
  </div></section>;
}
