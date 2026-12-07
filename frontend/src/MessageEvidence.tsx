import {agentName} from './language';
import {useState} from 'react';
import {EvidenceCitations,useRecordNavigation,useRecordTarget} from './InvestigationNavigation';
import {recordKey} from './investigationNavigationProjection';
import { ArrowRight, Radio } from 'lucide-react';
import type { Frame, Message } from './types';

export function availableMessages(frame:Frame|null,view:string):Message[]|null {
  const rows=view==='truth'?frame?.messages:frame?.private_views[view]?.inbox;
  return Array.isArray(rows)?rows:null;
}

export default function MessageEvidence({frame,view,pending=false}:{frame:Frame|null;view:string;pending?:boolean}) {
  const messages=availableMessages(frame,view);
  const [all,setAll]=useState(false);const nav=useRecordNavigation();
  const reveal=all||!!nav?.request?.keys.some(k=>k.startsWith('inbox-'));
  const indexed=(messages??[]).map((m,i)=>({m,i}));
  return <section className="messages-panel">
    <div className="panel-heading"><Radio size={16}/><h2>Message transport</h2><span>Explicit simulation overlay</span></div>
    {messages===null ? <p className="empty-cell">{frame?'Message records not recorded in this view.':pending?'Waiting for the requested saved message records.':'No saved frame loaded.'}</p> : <>
      <p className="investigation-caption">{view==='truth'?`${messages.length} available recorded messages, all statuses`:`${messages.length} available inbox entries; ${messages.filter(m=>m.status==='delivered').length} marked delivered`} · {reveal?messages.length:Math.min(12,messages.length)} shown below. Saved frame only; not a complete run history.</p>
      {messages.length>12&&!nav?.request?.keys.some(k=>k.startsWith('inbox-'))&&<button type="button" className="record-link" onClick={()=>setAll(a=>!a)}>{all?'Show latest 12 messages':'Show all available message records'}</button>}
      <div className="message-list">{(reveal?indexed:indexed.slice(-12)).slice().reverse().map(({m,i})=><MessageRow key={i} m={m} index={i}/>)}{!messages.length&&<p className="empty-cell">No available message records in this view at this tick.</p>}</div>
      {!!messages.length&&<details className="investigation-raw"><summary>All available message records ({messages.length})</summary><pre>{JSON.stringify(messages,null,2)}</pre></details>}
    </>}
  </section>;
}
function MessageRow({m,index}:{m:Message;index:number}) {
  const props=useRecordTarget(recordKey('inbox',index),`Message ${m.id} to ${m.recipient}`);
  return <details {...props} className="message-row">
        <summary><span>{agentName(m.sender)} · {m.sender} <ArrowRight size={12}/> {agentName(m.recipient)} · {m.recipient}</span><span className={'message-state '+m.status}>{m.status.replace('dropped_','')}</span></summary>
        <small>{m.kind} · t{m.created_tick} → t{m.due_tick} · {m.bytes} bytes</small>
        <pre>{JSON.stringify({payload:m.payload,evidence_ids:m.evidence_ids,status:m.status,created_tick:m.created_tick,due_tick:m.due_tick,resolved_tick:m.resolved_tick},null,2)}</pre>
      <EvidenceCitations ids={m.evidence_ids}/>
      </details>;
}
