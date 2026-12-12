import {agentName} from './language';
import {useState} from 'react';
import {RecordRow,useRecordNavigation} from './InvestigationNavigation';
import {recordKey} from './investigationNavigationProjection';
import type {Frame,ResearchRecord} from './types';
import {projectNetwork} from './projection';
import {recordedHostLabel} from './laboratory/nodeLabels';

const tick=(t:unknown)=>typeof t==='number'&&Number.isFinite(t)?'t'+t:'Not recorded';

type HostLabel=(reference:string|undefined)=>string;

function EvidenceRow({record:r,rowKey,actor,hostLabel}:{record:ResearchRecord;rowKey:string;actor:string;hostLabel:HostLabel}) {
  return <RecordRow record={rowKey} label={`Research evidence ${r.evidence_id} available to ${actor}`}>
    <td className="r4-evidence-host"><span className="r4-field-label" aria-hidden>{r.probe||r.kind==='probe'?'Target':'Recorded host'}</span>{hostLabel(r.host)}<small><strong>Source host: </strong>{hostLabel(r.source_host)}</small></td>
    <td className="r4-evidence-body"><span className="r4-field-label" aria-hidden>Evidence</span>{r.response??r.text??r.kind}<small>Evidence ID: {r.evidence_id}</small>
      {r.token_ref&&<small>Opaque reference {r.token_ref}<br/>Claimed scope: {r.claimed_scope??'unspecified'}</small>}<details className="r4-evidence-record-raw"><summary>Saved evidence record</summary><pre>{JSON.stringify(r,null,2)}</pre></details></td>
    <td><span className="r4-field-label" aria-hidden>Observed → delivered</span>{tick(r.observed_tick)} → {tick(r.received_tick)}</td>
    <td><span className="r4-field-label" aria-hidden>Origin / age</span>{agentName(r.origin)} · {r.origin}<small>{typeof r.age==='number'?`${r.age} ${r.age===1?'step':'steps'} old`:'Age not recorded'} · {r.stale===true?'Stale':r.stale===false?'Recent':'Freshness not recorded'} · {r.source||'Source not recorded'}</small></td>
  </RecordRow>;
}

const EvidenceTable=({rows,actor,hostLabel}:{rows:{r:ResearchRecord;key:string}[];actor:string;hostLabel:HostLabel})=><div className="decision-options r4-research-records"><table><thead><tr><th>Host and provenance</th><th>Evidence</th><th>Observed → delivered</th><th>Origin / age</th></tr></thead><tbody>{rows.map(({r,key})=><EvidenceRow key={key} record={r} rowKey={key} actor={actor} hostLabel={hostLabel}/>)}</tbody></table></div>;

export default function ResearchEvidence({frame,view,focus}:{frame:Frame|null;view:string;focus?:string|null}) {
  const [all,setAll]=useState(false);const nav=useRecordNavigation();
  const request=nav?.request;
  const reveal=all||!!request?.keys.some(k=>k.startsWith('research-'));
  if(frame?.engine_profile!=='enterprise_cc4_research')return null;
  const workers=Object.entries(frame.private_views).filter(([a])=>view==='truth'||a===view);
  const map=projectNetwork(frame,view);
  const hostLabel:HostLabel=reference=>recordedHostLabel(frame,view,reference,map);

  return <section className="mission-evidence"><div className="panel-heading"><h2>Investigation evidence at tick {frame.tick}</h2><span>{view==='truth'?'Researcher inspection of private records':'Delivered evidence only'}</span></div>
    <p className="field-hint">A note may be wrong. A connection test records what happened from one computer at one moment. Neither guarantees that a key will work or that the next test will give the same result.</p>
    {workers.map(([actor,data],owner)=>{
      // Index once in lens order; focusing on a worker must not rename any destination.
      const rows=(data.research_evidence??[]).map((r,i)=>({r,key:recordKey('research',i,owner)}));
      if(focus&&actor!==focus){
        const cited=request?.citationId?rows.filter(row=>request.keys.includes(row.key)):[];
        return cited.length?<article key={actor} aria-label={`Cited evidence outside agent focus, available to ${actor}`}><h3>Linked record · {agentName(actor)} · {actor}</h3><p className="field-hint">Outside agent focus. This exact citation is available in the current knowledge lens.</p><EvidenceTable rows={cited} actor={actor} hostLabel={hostLabel}/></article>:null;
      }
      return <article key={actor}>
        <h3>{agentName(actor)} · {actor} · access attempts {data.native.access_resources?.reserved??'Not recorded'}/{data.native.access_resources?.limit??'—'}</h3>
        {rows.length>18&&!request?.keys.some(k=>k.startsWith('research-'))&&<button type="button" className="record-link" onClick={()=>setAll(a=>!a)}>{all?'Show latest 18 research records':'Show all available research records'}</button>}
        <EvidenceTable rows={reveal?rows:rows.slice(-18)} actor={actor} hostLabel={hostLabel}/>
        {!Array.isArray(data.research_evidence)?<p>Research evidence not recorded in this view.</p>:!rows.length&&<p>No diagnostic or local artifact evidence delivered yet.</p>}
        <details><summary>All available research evidence ({data.research_evidence?.length ?? 'Not recorded'})</summary><pre>{data.research_evidence ? JSON.stringify(data.research_evidence,null,2) : 'Not recorded'}</pre></details>
        <details><summary>Public action manual and costs</summary><pre>{JSON.stringify(data.native.catalog,null,2)}</pre></details>
      </article>;
    })}
    {focus&&!workers.some(([actor])=>actor===focus)&&<p>Evidence for the focused agent is not available in this knowledge lens.</p>}
    {view==='truth'&&!focus&&<details><summary>Privileged defensive response and attempt history</summary><pre>{JSON.stringify({defender_events:frame.defender_events,research:frame.truth.research_truth},null,2)}</pre></details>}
  </section>;
}
