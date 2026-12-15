import {agentName} from './language';
import {ArrowUpRight} from 'lucide-react';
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
export function InspectorRecordLinks({frame,view,actor,onNavigate,compact=false}:{frame:Frame;view:string;actor:string;onNavigate:(t:NavigationTarget)=>void;compact?:boolean}) {
  if(!Object.hasOwn(frame.private_views,actor)||frame.private_views[actor].actor!==actor||actor==='Coordinator'||(view!=='truth'&&view!==actor))return null;
  return <nav aria-label={`Available records for ${actor}`} className={'inspector-record-links'+(compact?' r4-record-shortcuts':'')}><h3 className={compact?'sr-only':undefined}>Available recorded data</h3>{(['decision','action','inbox','research'] as RecordFamily[]).map(family=>{
    const target=actorTarget(frame,view,actor,family);const label=family==='research'?'Available evidence':family==='inbox'?(view==='truth'?'Addressed messages':'Inbox records'):family==='decision'?'Decisions':'Actions';
    return target?<button type="button" className="record-link" key={family} onClick={()=>onNavigate(target)} aria-label={`Open ${label.toLowerCase()} for ${actor} (${target.keys.length} available records)`}>{compact?<>{label} ({target.keys.length})<small>{agentName(actor)}</small></>:`${label} · ${target.keys.length} available`}</button>:<p className={compact?'sr-only':undefined} key={family}>{label}: {actorAvailability(frame,view,actor,family)}</p>;
  })}<p className={compact?'sr-only':'field-hint'}>Only records in the loaded frame and current lens. Addressed messages count every saved status for this recipient; the Messages tab can also show messages they sent. Evidence counts records available to the worker, including separately retained copies.</p></nav>;
}
export function EvidenceCitations({ids,compact=false,returnTo}:{ids:unknown;compact?:boolean;returnTo?:NavigationTarget['returnTo']}) {
  const nav=useRecordNavigation();
  if(!Array.isArray(ids))return <small>Evidence citations: Not recorded</small>;
  if(compact){
    const citations=ids.map(id=>({id,target:nav?citationTarget(nav.frame,nav.view,id):null}));
    const unmatched=citations.filter(c=>!c.target);
    const available=nav?.frame?Object.entries(nav.frame.private_views).filter(([actor])=>nav.view==='truth'||actor===nav.view).flatMap(([,actor])=>actor.research_evidence??[]):[];
    return <div className="evidence-citations compact-citations">
      {!ids.length&&<small>Recorded citations: None recorded</small>}
      <ul aria-label="Linked evidence">{citations.filter(c=>c.target).map(({id,target},i)=>{
        const kinds=[...new Set(available.filter(r=>r.evidence_id===id).map(r=>r.kind))];
        const label=kinds.length===1?kinds[0].replaceAll('_',' '):'Evidence';
        const count=target!.keys.length;
        return <li key={i}><button type="button" className="record-link" aria-label={`Open evidence ${id} (${count} available records)`} onClick={()=>nav!.navigate({...target!,returnTo})}>
          <span className="r4-citation-meta"><strong>{label}</strong><span> · {count} {count===1?'matching record':'matching records'}</span></span>
          <span className="r4-citation-id">Citation ID: <code>{String(id)}</code></span>
          <ArrowUpRight className="r4-citation-open" size={13} aria-hidden="true"/>
        </button></li>;
      })}</ul>
      {!!ids.length&&<details className="citation-technical"><summary>{unmatched.length?`${unmatched.length} unresolved citations · `:''}Citation IDs & availability</summary><ul aria-label="Recorded evidence citations">{citations.map(({id,target},i)=><li key={i}><span>{typeof id==='string'&&id.length?id:'Invalid or empty citation'} · {target?`${target.keys.length} exact matching records`:'no exact match in the loaded step and lens'}</span></li>)}</ul></details>}
    </div>;
  }
  return <div className="evidence-citations"><span>Recorded citations: </span>{!ids.length?<span>None recorded</span>:<ul aria-label="Recorded evidence citations">{ids.map((id,i)=>{
    const target=nav?citationTarget(nav.frame,nav.view,id):null;
    return <li key={i}>{target?<button type="button" className="record-link" aria-label={`Open evidence ${id} (${target.keys.length} available records)`} onClick={()=>nav!.navigate({...target,returnTo})}>{String(id)} · {target.keys.length} matching records</button>:<span>{typeof id==='string'&&id.length?id:'Invalid or empty citation'} · no exact match in the loaded step and lens</span>}</li>;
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
    const panel=element.closest<HTMLElement>('[role=tabpanel]');
    if(panel&&['auto','scroll'].includes(getComputedStyle(panel).overflowY)){
      // Keep the map and replay strip in place when the Case File scrolls.
      const area=panel.getBoundingClientRect(),row=element.getBoundingClientRect();
      if(row.top<area.top||row.bottom>area.bottom)panel.scrollTop+=row.top-area.top-8;
    }else element.scrollIntoView?.({block:'nearest',behavior:'auto'});
    element.focus({preventScroll:true});
  },[nav?.request,active,setActive,nav?.elements]);
}
