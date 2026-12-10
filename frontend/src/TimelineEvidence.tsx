import {agentName} from './language';
import type {Frame} from './types';
import {projectTimeline} from './timelineProjection';
import {includesActor} from './laboratory/caseScope';

export default function TimelineEvidence({frame,view,focus}:{frame:Frame|null;view:string;focus?:string|null}) {
  if(!frame)return <p>No saved frame loaded.</p>;
  if(!frame.engine_profile)return <p>Profile not recorded; timeline availability cannot be established.</p>;
  if(frame.engine_profile!=='enterprise_cc4_research')return <p>Timeline tracks are not recorded by this profile's existing timeline presentation.</p>;
  const tracks=Object.entries(projectTimeline(frame,view)).map(([name,events])=>({name,events:focus?events.filter(e=>includesActor(e.actor,view,focus)):events})).filter(({name,events})=>!focus||events.length>0||name==='Observed worker symptoms');
  const tick=(value:number|undefined)=>typeof value==='number'&&Number.isFinite(value)?`t${value}`:'Not recorded';
  return <section className="environment-evidence">
    <div className="panel-heading"><h2>Recorded tracks in saved frame t{frame.tick}</h2></div>
    <div className="environment-timeline">
      <p>Records saved in this frame · entries can carry earlier ticks · not a complete run history. Observation time and delivery time can differ; symptoms do not disclose a hidden defender decision. Use Replay to load other saved frames.</p>
      {focus&&<p>Showing records associated with {agentName(focus)}. Clear focus for other records in this lens.</p>}
      {tracks.map(({name:track,events})=><section key={track}><h3>{track}</h3>{events.length?<div className="timeline-scroll"><table><thead><tr><th>Observed tick</th><th>Delivered tick</th><th>Actor / source</th><th>Host</th><th>Recorded event</th></tr></thead><tbody>{events.map((e,i)=><tr key={i}><td>{tick(e.tick)}</td><td>{tick(e.received)}</td><td>{e.actor ? `${agentName(e.actor)} · ${e.actor}` : e.actor}</td><td>{e.host}</td><td>{e.event}</td></tr>)}</tbody></table></div>:<p>No recorded events in this track.</p>}</section>)}
      {view!=='truth'&&<section><h3>Defender tracks</h3><p>Not available in this view · private views do not include defender tracks.</p></section>}
    </div>
  </section>;
}
