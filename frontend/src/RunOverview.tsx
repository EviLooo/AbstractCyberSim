import type {Frame} from './types';
import {projectOverview} from './overviewProjection';
import {actionName,actionOutcome,actionTargetLabel} from './laboratory/presentation';
import {projectNetwork} from './projection';
import {nodeLabel,shortZoneLabel} from './laboratory/nodeLabels';
import {displayName} from './language';
import {Bot,Network as OrganizationIcon} from 'lucide-react';

export default function RunOverview({frame,view,onSelect,onSelectTarget,runStatus,selected,rail=false,coordinator=false}:{frame:Frame;view:string;onSelect:(actor:string)=>void;onSelectTarget?:(host:string)=>void;runStatus?:string;selected?:string|null;rail?:boolean;coordinator?:boolean}) {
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
      return <li key={host.id}>{onSelectTarget?<button type="button" className="record-link" onClick={()=>onSelectTarget(host.id)} aria-label={'Inspect mission target '+identity.label}>{identity.label}</button>:identity.label}</li>;
    })}</ul>:<p>{view==='truth'?'No target host is identified in the saved map.':'No recorded mission target can be identified among this agent’s observed hosts.'}</p>}
    <p><strong>{headline}</strong> · {view==='truth'&&frame.tick===0&&!data.success&&!frame.score.mission?.failure&&!['completed','stopped','interrupted','errored'].includes(frame.status)?'This saved step shows the starting state.':data.detail}</p>{data.hold&&<p>{data.hold}</p>}
  </div>;
  return <section className={'run-overview'+(data.success?' mission-complete':'')+(rail?' r4-agent-rail':'')} aria-label="Simulation overview">
    {rail?<details className="r4-mission-summary"><summary>Mission · {data.targets} / {data.targetCount} {view==='truth'?'targets reached':'own targets reached'}</summary>{goal}</details>:<>{goal}<div className="overview-progress"><span className="overview-label">{view==='truth'?'Targets reached':'Targets reached by this agent'}</span><strong>{data.targets}<span> / {data.targetCount}</span></strong></div></>}
    <div className="agent-activities" aria-label="Agent activity">{data.agents.map(agent=>{
      const objective=frame.objective_workers?.[agent.id];
      const action=frame.actions?.find(action=>action.actor===agent.id);
      return <article key={agent.id} className={'r4-agent-card'+(selected===agent.id?' selected':'')}>
        <button className="agent-activity" aria-pressed={selected===agent.id} aria-label={`${agent.name} ${rail&&action?`${actionName(action.proposal.action)}${action.proposal.target?' · '+action.proposal.target:''}`:agent.activity} ${rail&&action?actionOutcome(action):agent.result}`} onClick={()=>onSelect(agent.id)}>
          {rail?<><span className="r4-agent-identity"><span className="r4-avatar" aria-hidden="true"><Bot size={18}/></span><span><strong>{agent.name}</strong><small>{agent.id} · Worker</small></span></span><span className="r4-agent-latest" title={action?`${action.proposal.action} · ${action.proposal.target??''}`:agent.activity}>{action?<><strong>{actionName(action.proposal.action)}</strong><span>{actionTargetLabel(frame,view,action)}</span></>:agent.activity}</span><small className={'r4-agent-outcome '+(action?.valid===false?'rejected':action?.outcome??'')}>{action?actionOutcome(action):agent.result}</small></>:<><strong>{agent.name}</strong><span>{agent.activity}</span><small>{agent.result}</small></>}
        </button>
        {rail&&<div className="r4-agent-goal"><span>Goal</span><p>{objective?.objective?`${objective.objective.goal.replaceAll('_',' ')} · ${objective.objective.target}`:objective?'Waiting for a delivered objective':'Objective not recorded'}</p>
          {objective&&<details><summary>Goal details</summary><p>{objective.objective?.instructions||'Instructions not recorded'}</p>{objective.objective?.completion_criteria&&<p>Completion claim criteria: {objective.objective.completion_criteria}</p>}<p>{objective.note}</p><small>Saved status: {objective.status||'Not recorded'}</small></details>}
        </div>}
      </article>;
    })}{rail&&coordinator&&view==='truth'&&<article className={'r4-agent-card'+(selected==='Coordinator'?' selected':'')}><button className="agent-activity" aria-pressed={selected==='Coordinator'} onClick={()=>onSelect('Coordinator')}><span className="r4-agent-identity"><span className="r4-avatar coordinator" aria-hidden="true"><OrganizationIcon size={18}/></span><span><strong>Coordinator</strong><small>Coordinator</small></span></span><span className="r4-agent-latest">Delivered reports only</span><small className="r4-agent-outcome">{frame.coordinator?`${Object.keys(frame.coordinator.delivered_reports).length} retained reports`:'Coordinator state not recorded'}</small></button></article>}</div>
  </section>;
}
