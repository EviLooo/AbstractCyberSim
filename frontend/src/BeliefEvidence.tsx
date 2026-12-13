import {agentName} from './language';
import type {Frame} from './types';
import {projectBeliefs} from './beliefProjection';
import {includesActor} from './laboratory/caseScope';
import {projectNetwork} from './projection';
import {recordedHostSummary} from './laboratory/nodeLabels';
import {stepLabel} from './laboratory/presentation';

export default function BeliefEvidence({frame,view,focus}:{frame:Frame|null;view:string;focus?:string|null}) {
  if (!frame) return null;
  const selected = projectBeliefs(frame,view).filter(row=>includesActor(row.actor,view,focus));
  if (!selected.length) return null;
  const map=projectNetwork(frame,view);
  const host=(reference:string)=>{
    const label=recordedHostSummary(frame,view,reference,map);
    return <>{label}{reference&&reference!==label&&<details><summary>Saved host reference</summary><small>{reference}</small></details>}</>;
  };
  return <section className="environment-evidence belief-evidence r4-belief-records"><div className="panel-heading"><h2>Old clues and access changes</h2><span>{view==='truth' ? 'Researcher view of private evidence' : 'This worker only'}</span></div><div className="environment-details">
    <p>An old clue may still be correct. A report from another agent is not automatically confirmed. New clues keep the earlier history. Access-loss and recovery events come from the agent’s own connection status.</p>
    {selected.map(({actor,beliefs})=><details key={actor} open={view!=='truth'}><summary>{agentName(actor)} · {actor} · {beliefs.records.filter(r=>r.stale).length} stale · {beliefs.records.filter(r=>r.conflict).length} conflicting · {beliefs.events.length} access events</summary>
      {beliefs.records.length?<ul className="r4-record-list">{beliefs.records.map((r,i)=><li key={i} className="r4-record-card">
        <strong>{r.field||'Field not recorded'}</strong><dl>
          <div><dt>Observed host</dt><dd>{host(r.host)}</dd></div>
          <div><dt>Source</dt><dd>{agentName(r.origin)} · {r.origin}<small>{r.confirmation}</small></dd></div>
          <div><dt>Observed / received</dt><dd>{stepLabel(r.observed_tick)} / {stepLabel(r.received_tick)}</dd></div>
          <div><dt>Age / status</dt><dd>{Number.isFinite(r.age)?`${r.age} steps`:'Age not recorded'} · {r.stale===true?'STALE':r.stale===false?'RECENT':'Freshness not recorded'}{r.conflict?' · CONFLICT':''}</dd></div>
        </dl>
      </li>)}</ul>:<p>No saved clues in this frame.</p>}
      <h3>Access changes this agent noticed</h3>{beliefs.events.length ? <ul className="r4-record-list">{beliefs.events.map((e,i)=><li key={i} className="r4-record-card"><strong>{e.type.replaceAll('_',' ')}</strong><dl><div><dt>Observation</dt><dd>{stepLabel(e.tick)}</dd></div><div><dt>Recorded host</dt><dd>{host(e.host)}</dd></div></dl></li>)}</ul> : <p>No access loss or recovery observed.</p>}
      <details><summary>Preserved evidence history ({beliefs.history.length})</summary><pre>{JSON.stringify(beliefs.history,null,2)}</pre></details>
    </details>)}
    {view==='truth' && !focus && <details><summary>Saved environment settings (technical records)</summary><pre>{JSON.stringify(frame.complexity,null,2)}</pre></details>}
  </div></section>;
}
