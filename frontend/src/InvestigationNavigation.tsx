import { createContext, useCallback, useContext, useLayoutEffect, useMemo, useRef, useState } from 'react';
import type { Frame } from './types';
import {actorAvailability,actorTarget,citationTarget,type NavigationTarget,type RecordFamily} from './investigationNavigationProjection';

type Request=NavigationTarget&{context:object;nonce:object};
export function useInvestigationNavigation(frame:Frame|null,view:string,runId:string|null,selection:string|null,revision:string) {
  const context=useMemo(()=>({}),[frame,view,runId,selection,revision]);
  const current=useRef<object|null>(context);current.current=context;
  useLayoutEffect(()=>{current.current=context;return()=>{if(current.current===context)current.current=null;};},[context]);
  const [stored,setStored]=useState<Request|null>(null);
  useLayoutEffect(()=>{setStored(previous=>previous?.context===context?previous:null);},[context]);
  const request=stored?.context===context&&frame?stored:null;
  const elements=useRef(new Map<string,HTMLElement>());
  const navigate=useCallback((target:NavigationTarget)=>{
    if(current.current!==context||!frame)return;
    setStored({...target,context,nonce:{}});
  },[context,frame]);
  const clear=useCallback(()=>{if(current.current===context)setStored(null);},[context]);
  return {frame,view,request,navigate,clear,elements};
}
type Navigation=ReturnType<typeof useInvestigationNavigation>;
const Context=createContext<Navigation|null>(null);
export const InvestigationNavigationProvider=Context.Provider;
export const useRecordNavigation=()=>useContext(Context);
export function useRecordTarget(key:string,label:string) {
  const nav=useRecordNavigation();
  const highlighted=!!nav?.request?.keys.includes(key);
  const ref=useCallback((element:HTMLElement|null)=>{
    if(!nav)return;
    if(element)nav.elements.current.set(key,element);else nav.elements.current.delete(key);
  },[nav?.elements,key]);
  return {ref,tabIndex:-1,'data-record-key':key,'data-record-highlight':highlighted?'true':undefined,'aria-label':highlighted?`${label} · highlighted record`:undefined};
}
export function RecordArticle({record,label,children}:{record:string;label:string;children:React.ReactNode}) {
  const props=useRecordTarget(record,label);return <article {...props}>{children}</article>;
}
export function RecordRow({record,label,children}:{record:string;label:string;children:React.ReactNode}) {
  const props=useRecordTarget(record,label);return <tr {...props}>{children}</tr>;
}
export function InspectorRecordLinks({frame,view,actor,onNavigate}:{frame:Frame;view:string;actor:string;onNavigate:(t:NavigationTarget)=>void}) {
  if(!Object.hasOwn(frame.private_views,actor)||frame.private_views[actor].actor!==actor||actor==='Coordinator'||(view!=='truth'&&view!==actor))return null;
  return <nav aria-label={`Available records for ${actor}`} className="inspector-record-links"><h3>Available recorded data</h3>{(['decision','action','inbox','research'] as RecordFamily[]).map(family=>{
    const target=actorTarget(frame,view,actor,family);const label=family==='research'?'Available evidence':family==='inbox'?'Inbox messages':family==='decision'?'Decisions':'Actions';
    return target?<button type="button" className="record-link" key={family} onClick={()=>onNavigate(target)} aria-label={`Open ${label.toLowerCase()} for ${actor} (${target.keys.length} available records)`}>{label} · {target.keys.length} available</button>:<p key={family}>{label}: {actorAvailability(frame,view,actor,family)}</p>;
  })}<p className="field-hint">Exact worker/recipient matches in this saved frame; not complete history. Researcher message links include all recorded statuses addressed to this recipient; private links use only this worker’s available inbox.</p></nav>;
}
export function EvidenceCitations({ids}:{ids:unknown}) {
  const nav=useRecordNavigation();
  if(!Array.isArray(ids))return <small>Evidence citations: Not recorded</small>;
  return <div className="evidence-citations"><span>Recorded citations: </span>{!ids.length?<span>None recorded</span>:<ul aria-label="Recorded evidence citations">{ids.map((id,i)=>{
    const target=nav?citationTarget(nav.frame,nav.view,id):null;
    return <li key={i}>{target?<button type="button" className="record-link" aria-label={`Open evidence ${id} (${target.keys.length} available records)`} onClick={()=>nav!.navigate(target)}>{String(id)} · {target.keys.length} matching records</button>:<span>{typeof id==='string'&&id.length?id:'Invalid or empty citation'} · no matching research record in this view</span>}</li>;
  })}</ul>}</div>;
}
// Runs once per explicit request AFTER its tab mounts. No timer, scrolling animation,
// requestAnimationFrame or queued callback can outlive the accepted context.
export function useNavigationFocus(active:number,setActive:(n:number)=>void) {
  const nav=useRecordNavigation();const handled=useRef<object|null>(null);
  useLayoutEffect(()=>{
    const request=nav?.request;if(!request||handled.current===request.nonce)return;
    if(active!==request.tab){setActive(request.tab);return;}
    const element=nav.elements.current.get(request.keys[0]);
    if(!element?.isConnected)return;
    for(const key of request.keys){const row=nav.elements.current.get(key);if(row instanceof HTMLDetailsElement)row.open=true;}
    handled.current=request.nonce;
    element.scrollIntoView?.({block:'nearest',behavior:'auto'});element.focus({preventScroll:true});
  },[nav?.request,active,setActive,nav?.elements]);
}
