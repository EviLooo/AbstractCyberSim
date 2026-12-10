import {agentName} from '../language';
import type {Action,Frame} from '../types';
import {InspectorRecordLinks} from '../InvestigationNavigation';
import type {NavigationTarget} from '../investigationNavigationProjection';
import {actionName,actionOutcome,actionTargetLabel} from './presentation';

export default function CaseFileHeader({frame,view,focus,onClearFocus,selectedLabel,selectedActor,action,onInspector,onAction,onClearAction,onNavigate}:{
  frame:Frame|null;view:string;selectedLabel:string|null;selectedActor:string|null;action:Action|null;
  focus?:string|null;onClearFocus?:()=>void;
  onInspector:()=>void;onAction:()=>void;onClearAction:()=>void;onNavigate:(target:NavigationTarget)=>void;
}) {
  const latest=selectedActor?frame?.actions?.find(a=>a.actor===selectedActor):null;
  return <header className="r4-case-header"><div className="r4-case-title"><h2>Case File</h2><span>{view==='truth'?'Researcher records':`${agentName(view)} · own records`}</span></div>
    <div className="r4-case-scope" aria-label="Case File scope"><span>{focus?`Agent focus · ${agentName(focus)}`:view==='truth'?'All agents':'All records in this lens'}</span>{focus&&onClearFocus&&<button type="button" className="record-link" onClick={onClearFocus}>Clear agent focus</button>}</div>
    {action?<section className="r4-selection-summary" aria-label="Selected action"><strong>{agentName(action.actor)} · {actionName(action.proposal.action)}{frame?' → '+actionTargetLabel(frame,view,action):''}</strong><span>{actionOutcome(action)}</span><div><button className="record-link" onClick={onAction}>View action record</button><button className="record-link" onClick={onClearAction}>Clear action</button></div></section>
      :selectedLabel?<section className="r4-selection-summary" aria-label="Selected entity"><span className="r4-field-caption">Selected entity</span><strong>{selectedLabel}</strong>{latest&&<span>{actionName(latest.proposal.action)} · {actionOutcome(latest)}</span>}<button className="record-link" onClick={onInspector}>Full Inspector details</button></section>
      :<p className="r4-case-start">Start with Actions, or select an agent or host.</p>}
    {frame&&(action?.actor||selectedActor||focus)&&<InspectorRecordLinks frame={frame} view={view} actor={action?.actor??selectedActor??focus!} compact onNavigate={onNavigate}/>}
  </header>;
}
