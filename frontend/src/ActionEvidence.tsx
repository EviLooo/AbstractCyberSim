import {agentName} from './language';
import {EvidenceCitations,RecordRow} from './InvestigationNavigation';
import {recordKey} from './investigationNavigationProjection';
import type { Frame,Action } from './types';
import {actionName,actionOutcome} from './laboratory/presentation';
import {includesActor} from './laboratory/caseScope';

export default function ActionEvidence({ frame, view="truth",focus,onSelectAction,selectedAction }: { frame: Frame | null;view?:string;focus?:string|null;onSelectAction?:(action:Action,index:number)=>void;selectedAction?:number|null }) {
  const actions = (frame?.actions??[]).map((a,i)=>({a,i})).filter(({a})=>includesActor(a.actor,view,focus));
  const deferred=frame?.suppressed_proposals?.filter(p=>includesActor(p.actor,view,focus))??[];
  return <section className="actions-panel"><div className="panel-heading"><h2>Actions<span className="sr-only"> at step {frame?.tick ?? '—'}</span></h2><span>Recorded proposals and outcomes</span></div>
    <table><thead><tr><th>Worker / tick</th><th>Recorded proposal</th><th>Validation / outcome</th></tr></thead><tbody>{actions.map(({a,i}) => <RecordRow key={i} record={recordKey('action',i)} label={`Action for ${a.actor}`}>
      <td className="r4-action-actor">{agentName(a.actor)}</td>
      <td className="r4-action-content"><strong>{onSelectAction?<button type="button" className="record-link r4-action-select" aria-pressed={selectedAction===i} aria-label={`Select action for ${agentName(a.actor)}: ${actionName(a.proposal.action)} · ${a.proposal.target||'target not recorded'}`} onClick={()=>onSelectAction(a,i)}>{actionName(a.proposal.action)}</button>:actionName(a.proposal.action)}</strong><small className="mono">Target: {a.proposal.target || '—'}</small>
        <EvidenceCitations ids={a.proposal.basis_evidence_ids} compact returnTo={{tab:0,key:recordKey('action',i)}}/>
        <details className="action-technical"><summary>Action details</summary>
        <small>{agentName(a.actor)} · {a.actor}</small><small>Frame tick {frame?.tick}</small><small>Saved action: {a.proposal.action}</small>
        <div className="r4-validation-fields"><small>Gateway validation</small><strong>{a.valid === true ? 'Accepted' : a.valid === false ? 'Rejected' : 'Not recorded'}</strong>
          {a.rejection && <p className="error-text">{a.rejection}</p>}
          <small>Recorded execution outcome</small><span className={'outcome ' + a.outcome}>{a.outcome?.trim() ? a.outcome : 'Not recorded'}</span>
          {a.valid === false && <small>Rejected proposal; outcome does not confirm execution.</small>}
        </div>
        <small>{a.proposal.method??a.proposal.probe??''} {a.proposal.token_ref??''}</small>
        <small>Source session {a.proposal.session ?? 'Not recorded'}</small>
        <p>Recorded reason: {a.proposal.rationale?.trim() ? a.proposal.rationale : 'Not recorded'}</p>
        {a.duration !== undefined && a.proposal.action !== 'Sleep' && <small>Started tick {a.started_tick ?? 'Not recorded'} · {a.duration} ticks · {a.remaining_ticks ?? 'Not recorded'} remaining{a.submitted === false ? ' · continuation' : ''}</small>}
        <details><summary>Native action, checks & changes</summary><p>{a.concrete_action || a.native_action || 'Not recorded'}</p>
          <h3>Local prerequisites</h3>{a.preconditions ? <pre>{JSON.stringify(a.preconditions,null,2)}</pre> : <p>Not recorded</p>}
          <h3>Observed state changes</h3>{a.state_delta ? <pre>{JSON.stringify(a.state_delta,null,2)}</pre> : <p>Not recorded</p>}
        </details></details>
      </td>
      <td className="r4-action-outcome"><span className={'r4-outcome '+(a.valid===false?'rejected':a.outcome)}>{actionOutcome(a)}</span></td>
    </RecordRow>)}{!actions.length && <tr><td colSpan={3} className="empty-cell">{frame ? 'No recorded actions for this view at this tick.' : 'No saved frame loaded.'}</td></tr>}</tbody></table>
    {!!deferred.length && <details className="suppressed-actions"><summary>Proposals deferred by team tool capacity</summary><pre>{JSON.stringify(deferred,null,2)}</pre></details>}
  </section>;
}
