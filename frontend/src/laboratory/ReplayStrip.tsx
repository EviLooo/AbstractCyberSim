import {Pause,Play,ChevronLeft,ChevronRight} from 'lucide-react';
import {useId,useState} from 'react';
import type {Frame} from '../types';
import {agentName} from '../language';
import {stepLabels,stepPosition} from './presentation';
import {includesActor} from './caseScope';

type Props={frame:Frame|null;view:string;focus?:string|null;latest:number;requested:number|null;pending:boolean;unavailable?:boolean;playing:boolean;
  onSeek:(tick:number|null)=>void;onToggle:()=>void;onPause:()=>void;onRecords:(actor:string)=>void};

export default function ReplayStrip({frame,view,focus,latest,requested,pending,unavailable=false,playing,onSeek,onToggle,onPause,onRecords}:Props) {
  const [showEvents,setShowEvents]=useState(false);
  const scaleHelp=useId();
  const labels=stepLabels(latest,frame?.tick);
  const sparse=labels.length<latest+1;
  const value=requested??latest;
  const restart=!playing&&!pending&&!unavailable&&frame?.tick===latest&&latest>0;
  const toggleLabel=playing?'Pause saved replay':restart?'Restart saved replay from step 0':'Play saved replay';
  const actions=frame&&Array.isArray(frame.actions)?frame.actions.filter(a=>includesActor(a.actor,view,focus)):[];
  const recorded=new Set(actions.map(a=>a.actor));
  const railOrder=Object.keys(frame?.private_views??{});
  const actors=showEvents?[...railOrder.filter(actor=>recorded.has(actor)),...[...recorded].filter(actor=>!railOrder.includes(actor))]:[];
  const position=frame?stepPosition(frame.tick,latest):null;
  const seek=(tick:number|null)=>{onPause();onSeek(tick);};
  return <section className="r4-replay" aria-label="Saved replay">
    <div className="r4-replay-heading"><div className="r4-replay-state" role="status"><strong>{frame?`Viewing step ${frame.tick} of ${latest}${requested!==null||frame.tick!==latest?' · Replay':''}`:pending?`Loading saved step ${value}…`:'Saved step unavailable'}</strong>
      {frame&&pending&&<small>{requested===null?'Loading latest saved step…':`Loading step ${requested}…`}</small>}
      {unavailable&&<button type="button" className="text-button" onClick={()=>seek(requested)}>Retry saved step {value}</button>}</div>
      <div role="group" aria-label="Saved replay controls"><button type="button" className={restart?'text-button r4-replay-restart':'icon-button'} aria-label={toggleLabel} title={toggleLabel} disabled={latest<1} onClick={onToggle}>{playing?<Pause size={14}/>:<Play size={14}/>} {restart&&<span>Restart</span>}</button>
        <button className="icon-button" aria-label="Previous saved step" disabled={value<=0} onClick={()=>seek(Math.max(0,value-1))}><ChevronLeft size={15}/></button>
        <button className="icon-button" aria-label="Next saved step" disabled={value>=latest} onClick={()=>seek(Math.min(latest,value+1))}><ChevronRight size={15}/></button>
        <button className="text-button" onClick={()=>seek(null)}>Latest</button>
        <button type="button" className="text-button r4-replay-events-toggle" aria-expanded={showEvents} aria-label="Recorded action markers" onClick={()=>setShowEvents(open=>!open)}>Events</button></div>
    </div>
    <div className="r4-replay-grid"><div className="r4-replay-labels"><span>Step</span><span>Replay</span>{actors.map(actor=><span key={actor}>{agentName(actor)}</span>)}</div>
      <div className="r4-replay-tracks">
        {position!==null&&<div className="r4-current-step" aria-hidden="true" style={{left:`calc(${position}% + ${7*(1-2*position/100)}px)`}}/>}
        <div className="r4-step-axis">{labels.map(tick=><button key={tick} className="r4-step-number" style={{left:stepPosition(tick,latest)+'%'}} aria-label={`View saved step ${tick}`} aria-current={frame?.tick===tick?'step':undefined} onClick={()=>seek(tick)}>{tick}</button>)}</div>
        <div className="r4-range-row"><input type="range" aria-label="Replay step" aria-describedby={sparse?scaleHelp:undefined} aria-valuetext={frame?(pending||unavailable?`Viewing step ${frame.tick}, requested step ${value} ${unavailable?'unavailable':'loading'}`:`Displayed step ${frame.tick} of ${latest}`):`Requested step ${value}; saved state not loaded`} min={0} max={latest} value={value} onChange={event=>seek(Number(event.target.value))}/></div>
        {actors.map(actor=>{const count=actions.filter(a=>a.actor===actor).length;return <div key={actor} className="r4-event-track">{frame&&count>0&&<button type="button" className="r4-event" style={{left:stepPosition(frame.tick,latest)+'%'}} aria-label={`Open ${count} available action records for ${agentName(actor)} at step ${frame.tick}`} title="Records in the loaded frame; not complete history" onClick={()=>onRecords(actor)}/>}</div>;})}
      </div>
    </div>
    {sparse&&<p className="r4-replay-events-note" id={scaleHelp}>Scale numbers are guides. Use the slider or arrow keys to request any step; some saved steps may be missing.</p>}
    {showEvents&&<p className="r4-replay-events-note">{actors.length?'Markers open records at the displayed step. They do not control separate replays.':'No recorded actions to mark in this scope at the displayed step.'}</p>}
    <span className="sr-only">Markers show available records in the loaded frame only. Unmarked steps do not imply no activity. Saved replay makes no execution requests.</span>
  </section>;
}
