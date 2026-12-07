import {agentName} from './language';
import { useId, useRef, useState } from 'react';
import {useRecordNavigation,useNavigationFocus} from './InvestigationNavigation';
import type { Frame } from './types';
import { projectDecisions } from './decisionProjection';
import { projectBeliefs } from './beliefProjection';
import DecisionEvidence from './DecisionEvidence';
import ActionEvidence from './ActionEvidence';
import ResearchEvidence from './ResearchEvidence';
import MissionEvidence from './MissionEvidence';
import EnvironmentEvidence from './EnvironmentEvidence';
import BeliefEvidence from './BeliefEvidence';
import RouteEvidence from './RouteEvidence';
import MessageEvidence, {availableMessages} from './MessageEvidence';
import TimelineEvidence from './TimelineEvidence';

const tabs=['Actions & decisions','Messages','Evidence','Timeline'] as const;

function workerRecordCount(frame:Frame|null,view:string):number|null {
  if(!frame)return null;
  const actions=Array.isArray(frame.actions)?frame.actions:null;
  const decisions=frame.diagnostics&&frame.decisions?projectDecisions(frame,view).decisions:null;
  if(actions===null&&decisions===null)return null;
  return new Set([...(actions??[]).filter(a=>view==='truth'||a.actor===view).map(a=>a.actor),...Object.keys(decisions??{})]).size;
}

function EvidenceSections({frame,view,prefix}:{frame:Frame;view:string;prefix:string}) {
  const profileKnown=typeof frame.engine_profile==='string'&&frame.engine_profile.length>0;
  const enterprise=['enterprise_cc4','enterprise_cc4_research'].includes(frame.engine_profile??'');
  const beliefs=projectBeliefs(frame,view);
  const actors=view==='truth'?Object.values(frame.private_views):frame.private_views[view]?[frame.private_views[view]]:[];
  const pivot=actors.some(a=>a.native.pivot_enabled===true)?true:actors.length&&actors.every(a=>a.native.pivot_enabled===false)?false:null;
  // Age/recovery and beliefs are ONE existing component. Index it once, without duplicating records.
  const sections=[
    {key:'research',label:'Investigation evidence',content:frame.engine_profile==='enterprise_cc4_research'?<ResearchEvidence frame={frame} view={view}/>:<p>{profileKnown?'Not shown · investigative CC4 research evidence is not applicable to this profile.':'Profile not recorded; research evidence applicability is unknown.'}</p>},
    {key:'mission',label:'Mission progress',content:enterprise?<MissionEvidence frame={frame} view={view}/>:<p>{profileKnown?'Not shown · sustained mission presentation is not applicable to this profile.':'Profile not recorded; mission presentation applicability is unknown.'}</p>},
    {key:'environment',label:'Environment',content:enterprise?<EnvironmentEvidence frame={frame} view={view}/>:<p>{profileKnown?'Not shown · enterprise environment presentation is not applicable to this profile.':'Profile not recorded; environment presentation applicability is unknown.'}</p>},
    {key:'beliefs',label:'Beliefs · evidence age & recovery',content:beliefs.length?<BeliefEvidence frame={frame} view={view}/>:<p>Belief and recovery records not recorded in this view.</p>},
    {key:'routes',label:'Routes',content:pivot===true?<RouteEvidence frame={frame} view={view}/>:<p>{pivot===false?'Not shown · pivots are disabled in this scope.':'Pivot availability not recorded in this scope.'}</p>},
  ];
  return <div className="investigation-evidence-layout"><nav className="evidence-index" aria-label="Evidence section index">{sections.map(s=><a key={s.key} href={`#${prefix}-${s.key}`}>{s.label}</a>)}</nav>
    <div className="evidence-sections">{sections.map(s=><section key={s.key} id={`${prefix}-${s.key}`} tabIndex={-1} aria-label={s.label} className="evidence-section">{s.content}</section>)}</div>
  </div>;
}

export default function InvestigationPanel({frame,view,runId,pending=false}:{frame:Frame|null;view:string;runId:string;pending?:boolean}) {
  const [active,setActive]=useState(0),[focused,setFocused]=useState(0);
  const nav=useRecordNavigation();
  useNavigationFocus(active,n=>{setActive(n);setFocused(n);});
  const refs=useRef<(HTMLButtonElement|null)[]>([]);
  const id=useId();
  const messages=availableMessages(frame,view);
  const counts=[workerRecordCount(frame,view),messages===null?null:view==='truth'?messages.length:messages.filter(m=>m.status==='delivered').length];
  const scopedKey=`${runId}:${view}:${frame?.tick??'unavailable'}`;
  function navigate(event:React.KeyboardEvent<HTMLButtonElement>,index:number) {
    let next:number;
    if(event.key==='ArrowRight')next=(index+1)%tabs.length;
    else if(event.key==='ArrowLeft')next=(index+tabs.length-1)%tabs.length;
    else if(event.key==='Home')next=0;
    else if(event.key==='End')next=tabs.length-1;
    else if(event.key==='Enter'||event.key===' '){event.preventDefault();nav?.clear();setActive(index);return;}
    else return;
    event.preventDefault();nav?.clear();setFocused(next);refs.current[next]?.focus();
  }
  return <section className="investigation-workspace" aria-label="Investigation records">
    <div className="investigation-navigation"><div role="tablist" aria-label="Investigation tabs" aria-orientation="horizontal">{tabs.map((label,index)=><button key={label} type="button" role="tab" ref={element=>{refs.current[index]=element;}} id={`${id}-tab-${index}`} aria-controls={`${id}-panel-${index}`} aria-selected={active===index} tabIndex={focused===index?0:-1}
      onFocus={()=>setFocused(index)} onKeyDown={event=>navigate(event,index)} onClick={()=>{nav?.clear();setActive(index);setFocused(index);}}>
      {label}{index<2&&<><span aria-hidden="true" className="investigation-count">{counts[index]??'Not recorded'}</span><span className="sr-only"> · {counts[index]===null?'available count not recorded':`${counts[index]} ${index===0?'workers with available records':view==='truth'?'available recorded messages':'available delivered inbox messages'}`}</span></>}
    </button>)}</div></div>
    <p className="investigation-caption">{frame?`Saved frame t${frame.tick}`:'No saved frame loaded'} · {view==='truth'?'Researcher truth':`${agentName(view)} · private knowledge`} · tabs change what is shown, never the data.</p>
    {nav?.request&&<p role="status" className="record-navigation-notice">{nav.request.explanation} Highlight remains until a tab/context change or dismissal. <button type="button" className="record-link" onClick={nav.clear}>Clear record highlight</button></p>}
    {tabs.map((label,index)=><section key={label} role="tabpanel" id={`${id}-panel-${index}`} aria-labelledby={`${id}-tab-${index}`} tabIndex={0} hidden={active!==index} aria-busy={active===index&&pending}>
      {active===index&&<div key={scopedKey}>
        {active===0&&<><p className="investigation-caption">Count = distinct workers with an available action or displayed saved decision. Missing fields are not zero; this is not a complete run history.</p>
          <div className="decision-action-layout">
            <div>{frame&&!Array.isArray(frame.actions)?<p>Action records not recorded in this frame.</p>:<ActionEvidence frame={frame} view={view}/>}</div>
            <details className="decision-diagnostics" open={nav?.request?.keys.some(key=>key.startsWith('decision-')) || undefined}><summary>Decision diagnostics · research details</summary>
              {frame?.diagnostics?<DecisionEvidence frame={frame} view={view}/>:<section className="mission-evidence"><div className="panel-heading"><h2>Decision diagnostics</h2></div><p className="investigation-caption">{frame?'Saved decision diagnostics not recorded in this frame.':'No saved frame loaded.'} Baseline diagnostics are not a complete LLM decision log.</p></section>}
            </details>
          </div></>}
        {active===1&&<MessageEvidence frame={frame} view={view} pending={pending}/>}
        {active===2&&(frame?<EvidenceSections frame={frame} view={view} prefix={id}/>:<p>No saved frame loaded.</p>)}
        {active===3&&<TimelineEvidence frame={frame} view={view}/>}
      </div>}
    </section>)}
  </section>;
}
