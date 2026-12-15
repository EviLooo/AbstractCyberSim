import {agentName} from './language';
import { useId, useRef, useState,useLayoutEffect,type ReactNode } from 'react';
import {useRecordNavigation,useNavigationFocus} from './InvestigationNavigation';
import type { Frame,Action } from './types';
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
import {includesActor} from './laboratory/caseScope';

const tabs=['Actions & decisions','Messages','Evidence','Timeline'] as const;

function workerRecordCount(frame:Frame|null,view:string,focus?:string|null):number|null {
  if(!frame)return null;
  const actions=Array.isArray(frame.actions)?frame.actions:null;
  const decisions=frame.diagnostics&&frame.decisions?projectDecisions(frame,view).decisions:null;
  if(actions===null&&decisions===null)return null;
  return new Set([...(actions??[]).filter(a=>includesActor(a.actor,view,focus)).map(a=>a.actor),...Object.keys(decisions??{}).filter(a=>includesActor(a,view,focus))]).size;
}

function EvidenceSections({frame,view,prefix,focus}:{frame:Frame;view:string;prefix:string;focus?:string|null}) {
  const profileKnown=typeof frame.engine_profile==='string'&&frame.engine_profile.length>0;
  const enterprise=['enterprise_cc4','enterprise_cc4_research'].includes(frame.engine_profile??'');
  const beliefs=projectBeliefs(frame,view).filter(row=>includesActor(row.actor,view,focus));
  const actors=Object.entries(frame.private_views).filter(([actor])=>includesActor(actor,view,focus)).map(([,data])=>data);
  const pivot=actors.some(a=>a.native.pivot_enabled===true)?true:actors.length&&actors.every(a=>a.native.pivot_enabled===false)?false:null;
  // Age/recovery and beliefs are ONE existing component. Index it once, without duplicating records.
  const sections=[
    {key:'research',label:'Investigation evidence',content:frame.engine_profile==='enterprise_cc4_research'?<ResearchEvidence frame={frame} view={view} focus={focus}/>:<p>{profileKnown?'Not shown · investigative CC4 research evidence is not applicable to this profile.':'Profile not recorded; research evidence applicability is unknown.'}</p>},
    {key:'mission',label:'Mission progress',content:enterprise?<MissionEvidence frame={frame} view={view} focus={focus}/>:<p>{profileKnown?'Not shown · sustained mission presentation is not applicable to this profile.':'Profile not recorded; mission presentation applicability is unknown.'}</p>},
    {key:'environment',label:'Environment',content:enterprise?(focus?<p>Environment-wide records are outside agent focus. Clear focus to inspect the records allowed in this lens.</p>:<EnvironmentEvidence frame={frame} view={view}/>):<p>{profileKnown?'Not shown · enterprise environment presentation is not applicable to this profile.':'Profile not recorded; environment presentation applicability is unknown.'}</p>},
    {key:'beliefs',label:'Beliefs · evidence age & recovery',content:beliefs.length?<BeliefEvidence frame={frame} view={view} focus={focus}/>:<p>Belief and recovery records not recorded in this view.</p>},
    {key:'routes',label:'Routes',content:pivot===true?<RouteEvidence frame={frame} view={view} focus={focus}/>:<p>{pivot===false?'Not shown · pivots are disabled in this scope.':'Pivot availability not recorded in this scope.'}</p>},
  ];
  return <div className="investigation-evidence-layout"><nav className="evidence-index" aria-label="Evidence section index">{sections.map(s=><a key={s.key} href={`#${prefix}-${s.key}`}>{s.label}</a>)}</nav>
    <div className="evidence-sections">{sections.map(s=><section key={s.key} id={`${prefix}-${s.key}`} tabIndex={-1} aria-label={s.label} className="evidence-section">{s.content}</section>)}</div>
  </div>;
}

export default function InvestigationPanel({frame,view,runId,focus,pending=false,inspector,selection=null,inspectorRequest=0,onSelectAction,selectedAction,latestSavedStep,onSeekStep}: {frame:Frame|null;view:string;runId:string;focus?:string|null;pending?:boolean;inspector?:ReactNode;selection?:string|null;inspectorRequest?:number;onSelectAction?:(action:Action,index:number)=>void;selectedAction?:number|null;latestSavedStep?:number;onSeekStep?:(step:number)=>void}) {
  const [active,setActive]=useState(0),[focused,setFocused]=useState(0);
  const nav=useRecordNavigation();
  useNavigationFocus(active,n=>{setActive(n);setFocused(n);});
  const refs=useRef<(HTMLButtonElement|null)[]>([]);
  const destinations=inspector?[{label:'Inspector',index:4},...tabs.map((label,index)=>({label,index}))]:tabs.map((label,index)=>({label,index}));
  useLayoutEffect(()=>{if(inspector&&selection&&selection!==focus){setActive(4);setFocused(4);}},[selection,focus,!!inspector]);
  useLayoutEffect(()=>{if(inspectorRequest>0&&inspector){setActive(4);setFocused(4);}},[inspectorRequest]);
  const id=useId();
  const messages=availableMessages(frame,view,focus);
  const messageScope=JSON.stringify([runId,view,focus??null]);
  const [expandedMessages,setExpandedMessages]=useState<{scope:string;ids:Set<string>}>({scope:messageScope,ids:new Set()});
  const openMessages=expandedMessages.scope===messageScope?expandedMessages.ids:new Set<string>();
  function expandMessage(id:string,open:boolean) {
    setExpandedMessages(previous=>{
      const ids=previous.scope===messageScope?previous.ids:new Set<string>();
      if(previous.scope===messageScope&&ids.has(id)===open)return previous;
      const next=new Set(ids);if(open)next.add(id);else next.delete(id);return {scope:messageScope,ids:next};
    });
  }
  const pendingCount=view==='truth'?messages?.filter(m=>m.status==='pending').length:undefined;
  const counts=[workerRecordCount(frame,view,focus),messages===null?null:view==='truth'?messages.length:messages.filter(m=>m.status==='delivered').length];
  const scopedKey=JSON.stringify([runId,view,focus,frame?.tick]);
  function navigate(event:React.KeyboardEvent<HTMLButtonElement>,index:number) {
    let next:number;
    const at=destinations.findIndex(d=>d.index===index);
    if(event.key==='ArrowRight')next=destinations[(at+1)%destinations.length].index;
    else if(event.key==='ArrowLeft')next=destinations[(at+destinations.length-1)%destinations.length].index;
    else if(event.key==='Home')next=destinations[0].index;
    else if(event.key==='End')next=destinations.at(-1)!.index;
    else if(event.key==='Enter'||event.key===' '){event.preventDefault();nav?.clear();setActive(index);return;}
    else return;
    event.preventDefault();nav?.clear();setFocused(next);refs.current[next]?.focus();
  }
  const loadingRun=pending && !frame;
  return <section className="investigation-workspace" aria-label="Investigation records">
    <div className="investigation-navigation"><div role="tablist" aria-label="Investigation tabs" aria-orientation="horizontal">{destinations.map(({label,index})=><button key={label} type="button" role="tab" disabled={loadingRun} ref={element=>{refs.current[index]=element;}} id={`${id}-tab-${index}`} aria-label={inspector?label:undefined} aria-description={index===1&&pendingCount!=null?`${counts[1]} recorded messages including ${pendingCount} pending`:undefined} aria-controls={`${id}-panel-${index}`} aria-selected={active===index} tabIndex={focused===index?0:-1}
      onFocus={()=>setFocused(index)} onKeyDown={event=>navigate(event,index)} onClick={()=>{nav?.clear();setActive(index);setFocused(index);}}>
      {inspector&&index===0?'Actions':label}{index===1&&!!pendingCount&&<small aria-hidden="true" className="r4-pending">{pendingCount} pending</small>}{!loadingRun&&index<2&&<><span aria-hidden="true" className="investigation-count">{counts[index]??'Not recorded'}</span><span className="sr-only"> · {counts[index]===null?'available count not recorded':`${counts[index]} ${index===0?'workers with available records':view==='truth'?`available recorded messages including ${pendingCount} pending`:'available delivered inbox messages'}`}</span></>}
    </button>)}</div></div>
    <p className={'investigation-caption'+(inspector?' sr-only':'')}>{frame?`Displayed step ${frame.tick}`:loadingRun?'Loading saved frame':'No saved frame loaded'} · {view==='truth'?'Researcher truth':`${agentName(view)} · private knowledge`} · tabs change what is shown, never the data.</p>
    {nav?.request&&<p role="status" className="record-navigation-notice">{nav.request.explanation} Highlight remains until a tab/context change or dismissal. {nav.request.returnTo&&<button type="button" className="record-link" onClick={()=>{const target=nav.request?.returnTo;if(target)nav.navigate({tab:target.tab,keys:[target.key],explanation:'Returned to the source record in this saved frame.'});}}>{nav.request.returnTo.tab===0?'Back to action':'Back to message'}</button>} <button type="button" className="record-link" onClick={nav.clear}>Clear record highlight</button></p>}
    {destinations.map(({label,index})=><section key={label} role="tabpanel" id={`${id}-panel-${index}`} aria-labelledby={`${id}-tab-${index}`} tabIndex={loadingRun?-1:0} hidden={active!==index} aria-busy={active===index&&pending}>
      {active===index&&loadingRun&&<p className="investigation-caption">Loading saved records…</p>}
      {active===index&&!loadingRun&&<div key={scopedKey}>
        {active===0&&<><p className={'investigation-caption'+(inspector?' sr-only':'')}>Count = distinct workers with an available action or displayed saved decision. Missing fields are not zero; this is not a complete run history.</p>
          <div className="decision-action-layout">
            <div>{frame&&!Array.isArray(frame.actions)?<p>Action records not recorded in this frame.</p>:<ActionEvidence frame={frame} view={view} focus={focus} onSelectAction={onSelectAction} selectedAction={selectedAction}/>}</div>
            <details className="decision-diagnostics" open={nav?.request?.keys.some(key=>key.startsWith('decision-')) || undefined}><summary>Decision diagnostics · research details</summary>
              {frame?.diagnostics?<DecisionEvidence frame={frame} view={view} focus={focus}/>:<section className="mission-evidence"><div className="panel-heading"><h2>Decision diagnostics</h2></div><p className="investigation-caption">{frame?'Saved decision diagnostics not recorded in this frame.':'No saved frame loaded.'} Baseline diagnostics are not a complete LLM decision log.</p></section>}
            </details>
          </div></>}
        {active===1&&<MessageEvidence frame={frame} view={view} focus={focus} pending={pending} expanded={openMessages} onExpanded={expandMessage}/>}
        {active===2&&(frame?<EvidenceSections frame={frame} view={view} focus={focus} prefix={id}/>:<p>No saved frame loaded.</p>)}
        {active===3&&<TimelineEvidence frame={frame} view={view} focus={focus} latestSavedStep={latestSavedStep} onSeekStep={onSeekStep}/>}
        {active===4&&<>{inspector}{!selection&&<nav className="r4-inspector-index" aria-label="Available investigation records"><strong>Jump to records</strong><div>{[{index:0,label:'Actions',count:counts[0]},{index:1,label:'Messages',count:counts[1]},{index:2,label:'Evidence',count:null}].map(item=><button key={item.index} type="button" onClick={()=>{nav?.clear();setActive(item.index);setFocused(item.index);refs.current[item.index]?.focus();}}>Open {item.label}<span>{item.count===null?'Available records':`${item.count} available`}</span></button>)}</div></nav>}</>}
      </div>}
    </section>)}
  </section>;
}
