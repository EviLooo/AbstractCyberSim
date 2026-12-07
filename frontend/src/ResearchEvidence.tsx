import {agentName} from './language';
import {useState} from 'react';
import {RecordRow,useRecordNavigation} from './InvestigationNavigation';
import {recordKey} from './investigationNavigationProjection';
import type {Frame} from './types';
export default function ResearchEvidence({frame,view}:{frame:Frame|null;view:string}) {
  const [all,setAll]=useState(false);const nav=useRecordNavigation();
  const reveal=all||!!nav?.request?.keys.some(k=>k.startsWith('research-'));
  if(frame?.engine_profile!=='enterprise_cc4_research')return null;
  const workers=Object.entries(frame.private_views).filter(([a])=>view==='truth'||a===view);
  return <section className="mission-evidence"><div className="panel-heading"><h2>Investigation evidence at tick {frame.tick}</h2><span>{view==='truth'?'Researcher inspection of private records':'Delivered evidence only'}</span></div>
    <p className="field-hint">A note may be wrong. A connection test records what happened from one computer at one moment. Neither guarantees that a key will work or that the next test will give the same result.</p>
    {workers.map(([actor,data],owner)=><article key={actor}><h3>{agentName(actor)} · {actor} · access attempts {data.native.access_resources?.reserved??'Not recorded'}/{data.native.access_resources?.limit??'—'}</h3>{(data.research_evidence?.length??0)>18&&!nav?.request?.keys.some(k=>k.startsWith('research-'))&&<button type="button" className="record-link" onClick={()=>setAll(a=>!a)}>{all?'Show latest 18 research records':'Show all available research records'}</button>}<div className="decision-options"><table><thead><tr><th>Host / source</th><th>Evidence</th><th>Observed → delivered</th><th>Origin / age</th></tr></thead><tbody>{data.research_evidence?.map((r,i)=>({r,i})).slice(reveal?0:-18).map(({r,i})=><RecordRow key={i} record={recordKey('research',i,owner)} label={`Research evidence ${r.evidence_id} available to ${actor}`}><td>{r.host}<br/><small>{r.source_host??'Local artifact'}</small></td><td>{r.response??r.text??r.kind}<br/><small>Evidence ID: {r.evidence_id}</small><br/>{r.token_ref&&<small>Opaque reference {r.token_ref}<br/>Claimed scope: {r.claimed_scope??'unspecified'}</small>}</td><td>t{r.observed_tick} → t{r.received_tick}</td><td>{agentName(r.origin)} · {r.origin}<br/>{r.age} ticks · {r.stale?'stale':'recent'}<br/><small>{r.source}</small></td></RecordRow>)}</tbody></table></div>{!Array.isArray(data.research_evidence)?<p>Research evidence not recorded in this view.</p>:!data.research_evidence.length&&<p>No diagnostic or local artifact evidence delivered yet.</p>}<details><summary>All available research evidence ({data.research_evidence?.length ?? 'Not recorded'})</summary><pre>{data.research_evidence ? JSON.stringify(data.research_evidence,null,2) : 'Not recorded'}</pre></details><details><summary>Public action manual and costs</summary><pre>{JSON.stringify(data.native.catalog,null,2)}</pre></details></article>)}
    {view==='truth'&&<details><summary>Privileged defensive response and attempt history</summary><pre>{JSON.stringify({defender_events:frame.defender_events,research:frame.truth.research_truth},null,2)}</pre></details>}
  </section>;
}
