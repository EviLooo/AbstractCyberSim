import {agentName,displayName} from './language';
import {useState} from 'react';
import {EvidenceCitations,useRecordNavigation,useRecordTarget} from './InvestigationNavigation';
import {recordKey} from './investigationNavigationProjection';
import { ArrowRight, Radio } from 'lucide-react';
import type { Frame, Message } from './types';
import {indexedMessages} from './laboratory/caseScope';

export function availableMessages(frame:Frame|null,view:string,focus?:string|null):Message[]|null {
  return indexedMessages(frame,view,focus)?.map(entry=>entry.message)??null;
}

type Props={frame:Frame|null;view:string;pending?:boolean;focus?:string|null;
  expanded?:ReadonlySet<string>;onExpanded?:(id:string,open:boolean)=>void};

export default function MessageEvidence({frame,view,pending=false,focus,expanded,onExpanded}:Props) {
  const rows=indexedMessages(frame,view,focus);
  const [all,setAll]=useState(false);
  const nav=useRecordNavigation();
  const reveal=all||!!nav?.request?.keys.some(k=>k.startsWith('inbox-'));
  const delivered=rows?.filter(({message})=>message.status==='delivered').length;
  return <section className="messages-panel">
    <div className="panel-heading"><Radio size={16}/><h2>Message transport</h2><span>Saved frame only</span></div>
    {rows===null ? <p className="empty-cell">{frame?'Message records not recorded in this view.':pending?'Waiting for the requested saved message records.':'No saved frame loaded.'}</p> : <>
      <p className="investigation-caption">{view==='truth'?rows.length+' recorded messages, all statuses'+(focus?' (sent or addressed to this agent)':' (all agents)')+'; '+delivered+' delivered':rows.length+' available inbox entries; '+delivered+' marked delivered'}{focus?' · '+agentName(focus)+' focus':''} · {reveal?rows.length:Math.min(12,rows.length)} shown below. Counts refer to the loaded frame, not a complete run history.</p>
      {rows.length>12&&!nav?.request?.keys.some(k=>k.startsWith('inbox-'))&&<button type="button" className="record-link" onClick={()=>setAll(a=>!a)}>{all?'Show latest 12 messages':'Show all available message records'}</button>}
      <div className="message-list">{(reveal?rows:rows.slice(-12)).slice().reverse().map(({message,index})=><MessageRow key={message.id??index} m={message} index={index} focus={focus} expanded={expanded} onExpanded={onExpanded}/>)}{!rows.length&&<p className="empty-cell">No available message records in this view at this tick.</p>}</div>
      {!!rows.length&&<details className="investigation-raw"><summary>All available message records ({rows.length})</summary><pre>{JSON.stringify(rows.map(({message})=>message),null,2)}</pre></details>}
    </>}
  </section>;
}

const tick=(value:unknown)=>typeof value==='number'&&Number.isFinite(value)?'t'+value:'Not recorded';
const fieldName=(key:string)=>key.replaceAll('_',' ').replace(/^./,c=>c.toUpperCase());

function FieldValue({value}:{value:unknown}) {
  if(value===null||value===undefined)return <span>Not recorded</span>;
  if(Array.isArray(value))return value.length?<ul>{value.map((item,i)=><li key={i}><FieldValue value={item}/></li>)}</ul>:<span>Empty list</span>;
  if(typeof value==='object') {
    const fields=Object.entries(value);
    return fields.length?<dl>{fields.map(([key,item])=><div key={key}><dt title={key}>{fieldName(key)}</dt><dd><FieldValue value={item}/></dd></div>)}</dl>:<span>No fields recorded</span>;
  }
  if(value==='')return <span>Empty text</span>;
  return <span className="r4-message-value">{String(value)}</span>;
}

function MessageRow({m,index,focus,expanded,onExpanded}:{m:Message;index:number;focus?:string|null;expanded?:ReadonlySet<string>;onExpanded?:(id:string,open:boolean)=>void}) {
  const key=recordKey('inbox',index);
  const props=useRecordTarget(key,`Message ${m.id} to ${m.recipient}`);
  const [open,setOpen]=useState(false);
  const visible=expanded?expanded.has(m.id)||props['data-record-highlight']==='true':open||props['data-record-highlight']==='true';
  const direction=focus&&(m.sender===focus?'Sent by focused agent':m.recipient===focus?'Addressed to focused agent':null);
  const preview=Object.entries(m.payload??{}).find(([key,value])=>/^(text|message|summary|note|report)$/i.test(key)&&typeof value==='string')?.[1];
  return <details {...props} className="message-row r4-message-card" open={visible} onToggle={e=>{
    const next=e.currentTarget.open;
    if(onExpanded)onExpanded(m.id,next);else setOpen(next);
  }}>
    <summary>
      <span className="r4-message-route">{agentName(m.sender)} <ArrowRight size={13} aria-hidden/> {agentName(m.recipient)}</span>
      <span className={'message-state '+m.status}>{m.status?displayName(m.status):'Not recorded'}</span>
      <small className="r4-message-preview">{m.kind?fieldName(m.kind):'Type not recorded'} · {tick(m.created_tick)}{direction?' · '+direction:''}</small>
      {typeof preview==='string'&&preview.trim()&&<span className="r4-message-excerpt">{preview}</span>}
    </summary>
    {visible&&<div className="r4-message-body">
      <dl className="r4-message-meta">
        <div><dt>Sender</dt><dd>{agentName(m.sender)} · {m.sender}</dd></div>
        <div><dt>Recipient</dt><dd>{agentName(m.recipient)} · {m.recipient}</dd></div>
        <div><dt>Created</dt><dd>{tick(m.created_tick)}</dd></div>
        <div><dt>Scheduled</dt><dd>{tick(m.due_tick)}</dd></div>
        <div><dt>Resolved</dt><dd>{tick(m.resolved_tick)}</dd></div>
        <div><dt>Recorded size</dt><dd>{typeof m.bytes==='number'?m.bytes+' bytes':'Not recorded'}</dd></div>
      </dl>
      <h3>Recorded content</h3>
      <div className="r4-message-fields"><FieldValue value={m.payload}/></div>
      <EvidenceCitations ids={m.evidence_ids} returnTo={{tab:1,key}}/>
      <details className="investigation-raw"><summary>Raw JSON · original message record</summary><pre>{JSON.stringify(m,null,2)}</pre></details>
    </div>}
  </details>;
}
