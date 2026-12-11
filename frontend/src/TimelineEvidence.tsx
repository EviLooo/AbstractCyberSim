import {agentName} from './language';
import type {Frame} from './types';
import {projectTimeline} from './timelineProjection';
import {includesActor} from './laboratory/caseScope';
import {projectNetwork} from './projection';
import {recordedHostLabel} from './laboratory/nodeLabels';

type Props={frame:Frame|null;view:string;focus?:string|null;latestSavedStep?:number;onSeekStep?:(step:number)=>void};
const defenderClocks:[string,string,string][]=[['Defender signals','research_defender_signal','signal_tick'],['Defender decisions','research_defender_decision','decision_tick'],['Defender effects','research_defender_effect','effect_tick']];

export default function TimelineEvidence({frame,view,focus,latestSavedStep,onSeekStep}:Props) {
  if(!frame)return <p>No saved frame loaded.</p>;
  if(!frame.engine_profile)return <p>Profile not recorded; timeline availability cannot be established.</p>;
  if(frame.engine_profile!=='enterprise_cc4_research')return <p>Timeline tracks are not recorded by this profile's existing timeline presentation.</p>;
  const map=projectNetwork(frame,view);
  const response=view==='truth'?frame.truth.research_truth?.response as {history?:Record<string,unknown>[]} | undefined:undefined;
  // The existing projection coerces defender ticks with Number(). A blank
  // saved clock must not look like an observed event at step zero.
  const defenderTimes=new Map(defenderClocks.map(([track,type,key])=>[track,(response?.history??[]).filter(event=>event.type===type).map(event=>{
    const raw=event[key];return typeof raw==='number'||typeof raw==='string'&&raw.trim()?Number(raw):undefined;
  })]));
  const tracks=Object.entries(projectTimeline(frame,view)).map(([name,events])=>{
    const clocks=defenderTimes.get(name);
    return {name,events:events.map((entry,index)=>({...entry,tick:clocks?clocks[index]:entry.tick})).filter(entry=>!focus||includesActor(entry.actor,view,focus))};
  }).filter(({name,events})=>!focus||events.length>0||name==='Observed worker symptoms');
  const step=(value:number|undefined,clock:'observed'|'delivered')=>{
    if(value===undefined||!Number.isSafeInteger(value)||value<0)return 'Not recorded';
    if(!onSeekStep||latestSavedStep===undefined||value>latestSavedStep||value===frame.tick)return 'Step '+value;
    return <button type="button" className="record-link r4-timeline-step" aria-label={`View ${clock} step ${value}`} onClick={event=>{
      event.currentTarget.closest<HTMLElement>('[role="tabpanel"]')?.focus({preventScroll:true});
      onSeekStep(value);
    }}>Step {value}</button>;
  };
  return <section className="environment-evidence r4-timeline-records">
    <div className="panel-heading"><h2>Recorded tracks in saved frame t{frame.tick}</h2></div>
    <div className="environment-timeline">
      <p>Records saved in this frame · entries can carry earlier ticks · not a complete run history. Observation and delivery can occur at different steps. Symptoms do not disclose a hidden defender decision.</p>
      {onSeekStep&&<p>Select an observed or delivered step to open that saved frame.</p>}
      {focus&&<p>Showing records associated with {agentName(focus)}. Clear focus for other records in this lens.</p>}
      {tracks.map(({name:track,events})=><section key={track}><h3>{track}</h3>{events.length?
        <ul className="r4-record-list">{events.map((e,i)=>{
          const host=recordedHostLabel(frame,view,e.host,map);
          return <li key={i} className="r4-record-card">
          <strong>{e.event||'Event not recorded'}</strong>
          <dl><div><dt>Observed step</dt><dd>{step(e.tick,'observed')}</dd></div>
            <div><dt>Delivered step</dt><dd>{step(e.received,'delivered')}</dd></div>
            <div><dt>Actor / source</dt><dd>{e.actor?`${agentName(e.actor)} · ${e.actor}`:'Not recorded'}</dd></div>
            <div><dt>Recorded host</dt><dd>{host}{e.host&&host!==e.host&&<small>Saved identifier: {e.host}</small>}</dd></div></dl>
        </li>;})}</ul>:<p>No recorded events in this track.</p>}</section>)}
      {view!=='truth'&&<section><h3>Defender tracks</h3><p>Not available in this view · private views do not include defender tracks.</p></section>}
    </div>
  </section>;
}
