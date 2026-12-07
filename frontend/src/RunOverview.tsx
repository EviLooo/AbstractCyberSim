import type {Frame} from './types';
import {projectOverview} from './overviewProjection';

export default function RunOverview({frame,view,onSelect,runStatus,selected}:{frame:Frame;view:string;onSelect:(actor:string)=>void;runStatus?:string;selected?:string|null}) {
  const data=projectOverview(frame,view);
  const status=runStatus??frame.status;
  const headline=({ready:'Run ready',initializing:'Run preparing',running:'Run running',paused:'Run paused',stopped:'Run stopped',interrupted:'Run interrupted',completed:'Run completed',errored:'Run stopped with an error'} as Record<string,string>)[status]??data.headline;
  return <section className={'run-overview'+(data.success?' mission-complete':'')} aria-label="Simulation overview">
    <div className="overview-goal"><span className="overview-label">Goal</span><h2>Gain administrator access to {data.targetCount===1?'the target computer':`${data.targetCount} target computers`}.</h2>
      <p>{headline}. {data.detail}</p>{data.hold && <p>{data.hold}</p>}
    </div>
    <div className="overview-progress"><span className="overview-label">{view==='truth'?'Targets reached':'Targets reached by this agent'}</span><strong>{data.targets}<span> / {data.targetCount}</span></strong></div>
    <div className="agent-activities" aria-label="Agent activity">{data.agents.map(agent=><button key={agent.id} className="agent-activity" aria-pressed={selected===agent.id} onClick={()=>onSelect(agent.id)}>
      <strong>{agent.name}</strong><span>{agent.activity}</span><small>{agent.result}</small>
    </button>)}</div>
  </section>;
}
