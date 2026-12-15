import {agentName} from './language';
import type {Frame} from './types';
import {projectTimeline,type TimelineEntry} from './timelineProjection';
import {includesActor} from './laboratory/caseScope';
import {projectNetwork} from './projection';
import {recordedHostSummary} from './laboratory/nodeLabels';
import RecordedHostFields from './laboratory/RecordedHostFields';
import {stepLabel} from './laboratory/presentation';

type Props={frame:Frame|null;view:string;focus?:string|null;latestSavedStep?:number;onSeekStep?:(step:number)=>void};
const defenderClocks=[
  ['Defender signals','research_defender_signal','signal_tick','signal','Defender signal recorded'],
  ['Defender decisions','research_defender_decision','decision_tick','decision','Defender decision recorded'],
  ['Defender effects','research_defender_effect','effect_tick','effect','Defender action result recorded'],
] as const;

// Match the saved response and belief codes, not inferred causes or action outcomes.
// Sources: engine_worker/cc4/research/actions.py and backend/app/knowledge.py.
const probeLabels=new Map([
  ['tcp_handshake','TCP handshake observed'],['timeout','Probe timed out'],
  ['external_import_refused','Service refused external imports'],['external_import_accepted','Service accepted external imports'],
  ['password_and_account_token_supported','Service reported support for passwords and account tokens'],
]);
const beliefLabels=new Map([['access_lost','Agent observed access loss'],['access_recovered','Agent observed access recovery']]);
const defenderLabels=new Map([
  ['decision:PatchService','Defender chose to patch a service'],['decision:Restore','Defender chose to restore a host'],
  ['effect:PatchService','Service patch result recorded'],['effect:Restore','Host restore result recorded'],
]);

type EventDetails={title:string;code:string;source?:string;origin?:string;evidenceId?:string;sourceHost?:string;session?:number};
const eventKey=(entry:TimelineEntry)=>JSON.stringify([entry.actor,entry.host,entry.tick,entry.received,entry.event]);

// Add exact provenance to the projected rows without changing projection, order, or scope.
// Queues retain separate copies even when two projected rows look identical.
function workerDetails(frame:Frame,view:string) {
  const details=new Map<string,EventDetails[]>();
  const add=(entry:TimelineEntry,values:EventDetails)=>{
    const key=eventKey(entry),copies=details.get(key);
    if(copies)copies.push(values);else details.set(key,[values]);
  };
  for(const [actor,data] of Object.entries(frame.private_views)){
    if(view!=='truth'&&actor!==view)continue;
    for(const e of data.beliefs?.events??[]){
      add({tick:e.tick,actor,host:e.host,event:e.type.replaceAll('_',' ')},
        {title:beliefLabels.get(e.type)??'Recorded access event',code:e.type,source:e.source,session:e.session_id});
    }
    for(const e of data.research_evidence??[]){
      if(!e.response)continue;
      add({tick:e.observed_tick,received:e.received_tick,actor,host:e.host,event:`${e.response} · ${e.origin} · ${e.source}`},
        {title:probeLabels.get(e.response)??'Recorded observation',code:e.response,source:e.source,origin:e.origin,evidenceId:e.evidence_id,sourceHost:e.source_host});
    }
  }
  return details;
}

export default function TimelineEvidence({frame,view,focus,latestSavedStep,onSeekStep}:Props) {
  if(!frame)return <p>No saved frame loaded.</p>;
  if(!frame.engine_profile)return <p>Profile not recorded; timeline availability cannot be established.</p>;
  if(frame.engine_profile!=='enterprise_cc4_research')return <p>Timeline tracks are not recorded by this profile's existing timeline presentation.</p>;
  const map=projectNetwork(frame,view);
  const response=view==='truth'?frame.truth.research_truth?.response as {history?:Record<string,unknown>[]} | undefined:undefined;
  // The existing projection coerces defender ticks with Number(). A blank
  // saved clock must not look like an observed event at step zero.
  const defenderTracks=new Map<string,{rows:Record<string,unknown>[];clock:string;clockLabel:'signal'|'decision'|'effect';title:string}>(
    defenderClocks.map(([name,type,clock,clockLabel,title])=>[name,{rows:(response?.history??[]).filter(event=>event.type===type),clock,clockLabel,title}])
  );
  const observed=workerDetails(frame,view);
  const tracks=Object.entries(projectTimeline(frame,view)).map(([name,events])=>{
    const track=defenderTracks.get(name);
    return {name,events:events.map((entry,index)=>{
      const saved=track?.rows[index];
      const rawClock=track&&saved?.[track.clock];
      const tick=track?(typeof rawClock==='number'||typeof rawClock==='string'&&rawClock.trim()?Number(rawClock):undefined):entry.tick;
      const detail=track?undefined:observed.get(eventKey(entry))?.shift();
      const title=track?(defenderLabels.get(`${track.clockLabel}:${saved?.action}`)??track.title):detail?.title??'Recorded observation';
      return {...entry,tick,saved,detail,clock:track?.clockLabel??'observed',title};
    }).filter(entry=>!focus||includesActor(entry.actor,view,focus))};
  }).filter(({name,events})=>!focus||events.length>0||name==='Observed worker symptoms');
  const step=(value:number|undefined,clock:string)=>{
    if(value===undefined||!Number.isSafeInteger(value)||value<0)return 'Not recorded';
    if(!onSeekStep||latestSavedStep===undefined||value>latestSavedStep||value===frame.tick)return stepLabel(value);
    return <button type="button" className="record-link r4-timeline-step" aria-label={`View ${clock} step ${value}`} onClick={event=>{
      event.currentTarget.closest<HTMLElement>('[role="tabpanel"]')?.focus({preventScroll:true});
      onSeekStep(value);
    }}>Step {value}</button>;
  };
  return <section className="environment-evidence r4-timeline-records">
    <div className="panel-heading"><h2>Recorded tracks for step {frame.tick}</h2></div>
    <div className="environment-timeline">
      <p>These records are from the displayed step and may refer to earlier steps. Observation and delivery can occur at different steps. Symptoms do not disclose a hidden defender decision.</p>
      {onSeekStep&&<p>Select a recorded step to open its saved state.</p>}
      {focus&&<p>Showing records associated with {agentName(focus)}. Clear focus for other records in this lens.</p>}
      {tracks.map(({name:track,events})=><section key={track}><h3>{track}</h3>{events.length?
        <ul className="r4-record-list">{events.map((e,i)=>{
          const host=recordedHostSummary(frame,view,e.host,map);
          return <li key={i} className="r4-record-card">
          <strong>{e.title}</strong>
          <dl><div><dt className="r4-timeline-clock">{e.clock} step</dt><dd>{step(e.tick,e.clock)}</dd></div>
            {e.clock==='observed'&&<div><dt>Delivered step</dt><dd>{step(e.received,'delivered')}</dd></div>}
            <div><dt>{e.saved?'Actor / source':'Available to'}</dt><dd>{e.actor?agentName(e.actor):'Not recorded'}</dd></div>
            <div><dt>Recorded host</dt><dd>{host}</dd></div></dl>
          <details><summary>Recorded event details</summary><div className="r4-saved-fields">
            <small>Event code: <code>{e.detail?.code??String(e.saved?.type??(e.event||'Not recorded'))}</code></small>
            {e.actor&&<small>Saved actor / source: <code>{e.actor}</code></small>}
            {e.detail?.origin&&<small>Recorded origin: <code>{e.detail.origin}</code></small>}
            {e.detail?.source&&<small>Recorded source: <code>{e.detail.source}</code></small>}
            {e.detail?.evidenceId&&<small>Evidence ID: <code>{e.detail.evidenceId}</code></small>}
            {e.detail?.session!==undefined&&<small>Session ID: <code>{e.detail.session}</code></small>}
            <RecordedHostFields frame={frame} view={view} reference={e.host} label="Recorded host" map={map}/>
            {e.detail?.sourceHost&&<RecordedHostFields frame={frame} view={view} reference={e.detail.sourceHost} label="Source host" map={map}/>}
            {e.saved&&<small>Saved event: <code>{e.event}</code></small>}
          </div></details>
        </li>;})}</ul>:<p>No recorded events in this track.</p>}</section>)}
      {view!=='truth'&&<section><h3>Defender tracks</h3><p>Not available in this view · private views do not include defender tracks.</p></section>}
    </div>
  </section>;
}
