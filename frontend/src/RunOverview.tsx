import type {Frame} from './types';
import {projectOverview} from './overviewProjection';
import {actionName,actionOutcome,actionTargetLabel} from './laboratory/presentation';
import {projectNetwork} from './projection';
import {compactAgentTarget,hostSummary,nodeLabel,resolveHostReference,shortZoneLabel} from './laboratory/nodeLabels';
import RecordedHostFields from './laboratory/RecordedHostFields';
import {ObjectiveRecordFields,ObjectiveSummary} from './laboratory/ObjectiveSummary';
import ObjectiveProgress from './ObjectiveProgress';
import {displayName} from './language';
import {Bot,Network as OrganizationIcon} from 'lucide-react';

export function LoadingAgentRail({count}:{count:number}) {
  return <section className="run-overview r4-agent-rail" aria-label="Loading agent records" aria-busy="true">
    <div className="agent-activities" aria-hidden="true">
      {Array.from({length:count},(_,i)=><div key={i} className="r4-agent-placeholder"><span/><span/><span/></div>)}
    </div>
  </section>;
}

export default function RunOverview({frame,view,onSelect,onSelectTarget,runStatus,selected,rail=false,coordinator=false,supportsWorkerObjectives=false}:{frame:Frame;view:string;onSelect:(actor:string)=>void;onSelectTarget?:(host:string)=>void;runStatus?:string;selected?:string|null;rail?:boolean;coordinator?:boolean;supportsWorkerObjectives?:boolean}) {
  const data=projectOverview(frame,view);
  const status=runStatus??frame.status;
  const headline=displayName(status);
  const projected=projectNetwork(frame,view);
  const own=frame.private_views[view];
  const targets=projected.hosts.filter(host=>view==='truth'?host.target:own?.mission?.target_names.includes(host.id)&&own.native.known.hostname.includes(host.id));
  const goal=<div className="overview-goal">
    <span className="overview-label">Mission objective</span><h2>Gain administrator access to {data.targetCount===1?'the target computer':`${data.targetCount} target computers`}.</h2>
    {targets.length?<ul className="r4-mission-targets">{targets.map(host=>{
      const zone=projected.zones.find(z=>z.id===host.subnet),identity=nodeLabel(frame,view,host,zone?shortZoneLabel(zone.label):undefined);
      const label=hostSummary(identity);
      return <li key={host.id}>{onSelectTarget?<button type="button" className="record-link" onClick={()=>onSelectTarget(host.id)} aria-label={'Inspect mission target '+label}>{label}</button>:label}</li>;
    })}</ul>:<p>{view==='truth'?'No target host is identified in the saved map.':'No recorded mission target can be identified among this agent’s observed hosts.'}</p>}
    <p><strong>{headline}</strong> · {view==='truth'&&frame.tick===0&&!data.success&&!frame.score.mission?.failure&&!['completed','stopped','interrupted','errored'].includes(frame.status)?'This saved step shows the starting state.':data.detail}</p>{data.hold&&<p>{data.hold}</p>}
  </div>;
  // Use the projected actors so even the presence of a peer's goal isn't shown in a private lens.
  const hasGoals=rail&&supportsWorkerObjectives&&data.agents.some(agent=>frame.objective_workers?.[agent.id]?.objective);
  return <><section className={'run-overview'+(data.success?' mission-complete':'')+(rail?' r4-agent-rail':'')} aria-label="Simulation overview">
    {rail?<details className="r4-mission-summary"><summary>Mission · {data.targets} / {data.targetCount} {view==='truth'?'targets reached':'own targets reached'}</summary>{goal}</details>:<>{goal}<div className="overview-progress"><span className="overview-label">{view==='truth'?'Targets reached':'Targets reached by this agent'}</span><strong>{data.targets}<span> / {data.targetCount}</span></strong></div></>}
    <div className="agent-activities" aria-label="Agent activity">{data.agents.map(agent=>{
      const objective=frame.objective_workers?.[agent.id];
      const action=frame.actions?.find(action=>action.actor===agent.id);
      // The action contract requires a target for every proposal except Sleep.
      const targetAction=action&&action.proposal.action!=='Sleep'?action:null;
      const identity=rail&&targetAction&&(view==='truth'||targetAction.actor===view)
        ?resolveHostReference(frame,view,targetAction.proposal.target,projected):null;
      const target=targetAction
        ?targetAction.proposal.target?(identity?hostSummary(identity):actionTargetLabel(frame,view,targetAction,projected)):'Not recorded'
        :null;
      const compactTarget=identity&&compactAgentTarget(identity,view,projected.zones);
      const assignment=view==='truth'&&coordinator?frame.coordinator?.assignments?.[agent.id]:undefined;
      const assigned=!!assignment&&!!action&&assignment.action===action.proposal.action&&assignment.target===action.proposal.target;
      const activity=action?actionName(action.proposal.action):agent.activity;
      const outcome=action?actionOutcome(action):agent.result;
      const goalSummary=supportsWorkerObjectives&&objective?.objective?<><span className="r4-agent-field-label">Goal:</span>{' '}<ObjectiveSummary frame={frame} view={view} state={objective} map={projected} shownHost={identity?.key}/></>:null;
      return <article key={agent.id} className={'r4-agent-card'+(selected===agent.id?' selected':'')}>
        <button className={rail?'agent-activity r4-worker-activity':'agent-activity'} aria-pressed={selected===agent.id}
          aria-label={rail?`${agent.name} · Worker · ${activity} · ${outcome}${target?` · Target: ${target}`:''}`:`${agent.name} · ${agent.activity} · ${agent.result}`} onClick={()=>onSelect(agent.id)}>
          {rail?<>
            <span className="r4-agent-identity"><span className="r4-avatar" aria-hidden="true"><Bot size={18}/></span><span><strong>{agent.name}</strong><small>Worker</small></span></span>
            <span className="r4-agent-action"><strong>{activity}</strong><small className={'r4-agent-outcome '+(action?.valid===false?'rejected':action?.outcome??'')}>{outcome}</small></span>
            {target&&<span className="r4-agent-target">
              <span className={compactTarget?'r4-agent-target-full':undefined}><span className="r4-agent-field-label">Target:</span> {target}</span>
              {compactTarget&&<span className="r4-agent-target-compact">{compactTarget.name}{' '}<span className="r4-agent-target-location">· {compactTarget.zone}</span></span>}
            </span>}
          </>:<><strong>{agent.name}</strong><span>{agent.activity}</span><small>{agent.result}</small></>}
        </button>
        {rail&&<div className="r4-agent-goal">
          {goalSummary&&<p className="r4-agent-goal-summary">{goalSummary}</p>}
          <details><summary>Recorded details</summary>
            {goalSummary&&<p className="r4-agent-goal-in-details">{goalSummary}</p>}
            <div className="r4-saved-fields">{assigned&&<small>Assigned by Coordinator</small>}<small>Agent ID: <code>{agent.id}</code></small>
            {action&&<><small>Saved action: <code>{action.proposal.action}</code></small><RecordedHostFields frame={frame} view={view} reference={action.proposal.target} label="Action target" map={projected}/></>}
            {compactTarget?.shortenedZone&&<small>Target zone: {identity?.zone}</small>}
            <ObjectiveRecordFields frame={frame} view={view} state={objective} map={projected}/></div>
            {objective&&<>{objective.objective?<p>{objective.objective.instructions||'Instructions not recorded'}</p>:supportsWorkerObjectives&&objective.objective_id&&<p>Objective not recorded</p>}{objective.objective?.completion_criteria&&<p>Completion claim criteria: {objective.objective.completion_criteria}</p>}{objective.note&&<p>{objective.note}</p>}<small>Saved objective status: {objective.status||'Not recorded'}</small></>}
          </details>
        </div>}
      </article>;
    })}{rail&&coordinator&&view==='truth'&&<article className={'r4-agent-card'+(selected==='Coordinator'?' selected':'')}><button className="agent-activity" aria-pressed={selected==='Coordinator'} onClick={()=>onSelect('Coordinator')}><span className="r4-agent-identity"><span className="r4-avatar coordinator" aria-hidden="true"><OrganizationIcon size={18}/></span><span><strong>Coordinator</strong></span></span><span className="r4-agent-latest">Assigns work and receives reports</span><small className="r4-agent-outcome">{frame.coordinator?`${Object.keys(frame.coordinator.delivered_reports).length} retained reports`:'Coordinator state not recorded'}</small></button></article>}</div>
  </section>
    {hasGoals&&<details className="objective-details"><summary>Agent goals · recorded objectives</summary><ObjectiveProgress frame={frame} view={view}/></details>}
  </>;
}
