import type {Frame} from './types';
import {projectOverview} from './overviewProjection';
import {actionName,actionOutcome,actionTargetLabel} from './laboratory/presentation';
import {Bot,Network as OrganizationIcon} from 'lucide-react';

export default function RunOverview({frame,view,onSelect,runStatus,selected,rail=false,coordinator=false}:{frame:Frame;view:string;onSelect:(actor:string)=>void;runStatus?:string;selected?:string|null;rail?:boolean;coordinator?:boolean}) {
  const data=projectOverview(frame,view);
  const status=runStatus??frame.status;
  const headline=({ready:'Run ready',initializing:'Run preparing',running:'Run running',paused:'Run paused',stopped:'Run stopped',interrupted:'Run interrupted',completed:'Run completed',errored:'Run stopped with an error'} as Record<string,string>)[status]??data.headline;
  return <section className={'run-overview'+(data.success?' mission-complete':'')+(rail?' r4-agent-rail':'')} aria-label="Simulation overview">
    {rail?<details className="r4-mission-summary"><summary>Mission · {data.targets} / {data.targetCount} {view==='truth'?'targets reached':'own targets reached'}</summary>    <div className="overview-goal"><span className="overview-label">Goal</span><h2>Gain administrator access to {data.targetCount===1?'the target computer':`${data.targetCount} target computers`}.</h2>
      {rail?<details className="r4-mission-details"><summary>{headline} · mission details</summary><p>{data.detail}</p>{data.hold&&<p>{data.hold}</p>}</details>:<><p>{headline}. {data.detail}</p>{data.hold && <p>{data.hold}</p>}</>}
    </div>
    <div className="overview-progress"><span className="overview-label">{view==='truth'?'Targets reached':'Targets reached by this agent'}</span><strong>{data.targets}<span> / {data.targetCount}</span></strong></div>
</details>:<>    <div className="overview-goal"><span className="overview-label">Goal</span><h2>Gain administrator access to {data.targetCount===1?'the target computer':`${data.targetCount} target computers`}.</h2>
      {rail?<details className="r4-mission-details"><summary>{headline} · mission details</summary><p>{data.detail}</p>{data.hold&&<p>{data.hold}</p>}</details>:<><p>{headline}. {data.detail}</p>{data.hold && <p>{data.hold}</p>}</>}
    </div>
    <div className="overview-progress"><span className="overview-label">{view==='truth'?'Targets reached':'Targets reached by this agent'}</span><strong>{data.targets}<span> / {data.targetCount}</span></strong></div>
</>}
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
