import {Pause,Play,ChevronLeft,ChevronRight} from 'lucide-react';
import type {Frame} from '../types';
import {agentName} from '../language';
import {stepLabels,stepPosition} from './presentation';

type Props={frame:Frame|null;view:string;latest:number;requested:number|null;pending:boolean;playing:boolean;
  onSeek:(tick:number|null)=>void;onToggle:()=>void;onPause:()=>void;onRecords:(actor:string)=>void};

export default function ReplayStrip({frame,view,latest,requested,pending,playing,onSeek,onToggle,onPause,onRecords}:Props) {
  const value=requested??latest;
  const actors=frame?Object.keys(frame.private_views).filter(actor=>view==='truth'||actor===view):[];
  const actions=frame&&Array.isArray(frame.actions)?frame.actions.filter(a=>view==='truth'||a.actor===view):[];
  const position=frame?stepPosition(frame.tick,latest):null;
  const seek=(tick:number|null)=>{onPause();onSeek(tick);};
  return <section className="r4-replay" aria-label="Saved replay">
    <div className="r4-replay-heading"><strong role="status">{pending?`Loading saved step ${value}…`:frame?`Viewing step ${frame.tick} of ${latest}${requested===null?'':' · Replay'}`:'Saved step unavailable'}</strong>
      <div role="group" aria-label="Saved replay controls"><button className="icon-button" aria-label={playing?'Pause saved replay':'Play saved replay'} onClick={onToggle}>{playing?<Pause size={14}/>:<Play size={14}/>}</button>
        <button className="icon-button" aria-label="Previous saved step" disabled={value<=0} onClick={()=>seek(Math.max(0,value-1))}><ChevronLeft size={15}/></button>
        <button className="icon-button" aria-label="Next saved step" disabled={value>=latest} onClick={()=>seek(Math.min(latest,value+1))}><ChevronRight size={15}/></button>
        <button className="text-button" onClick={()=>seek(null)}>Latest</button></div>
    </div>
    <div className="r4-replay-grid"><div className="r4-replay-labels"><span>Step</span><span>Replay</span>{actors.map(actor=><span key={actor}>{agentName(actor)}</span>)}</div>
      <div className="r4-replay-tracks">
        {position!==null&&<div className="r4-current-step" aria-hidden="true" style={{left:`calc(${position}% + ${7*(1-2*position/100)}px)`}}/>}
        <div className="r4-step-axis">{stepLabels(latest,frame?.tick).map(tick=><button key={tick} className="r4-step-number" style={{left:stepPosition(tick,latest)+'%'}} aria-label={`View saved step ${tick}`} aria-current={frame?.tick===tick?'step':undefined} onClick={()=>seek(tick)}>{tick}</button>)}</div>
        <div className="r4-range-row"><input type="range" aria-label="Replay tick" aria-valuetext={frame&&!pending?`Loaded step ${frame.tick} of ${latest}`:`Requested step ${value}; saved frame not loaded`} min={0} max={latest} value={value} onChange={event=>seek(Number(event.target.value))}/></div>
        {actors.map(actor=>{const count=actions.filter(a=>a.actor===actor).length;return <div key={actor} className="r4-event-track">{frame&&count>0&&<button type="button" className="r4-event" style={{left:stepPosition(frame.tick,latest)+'%'}} aria-label={`Open ${count} available action records for ${agentName(actor)} at step ${frame.tick}`} title="Records in the loaded frame; not complete history" onClick={()=>onRecords(actor)}/>}</div>;})}
      </div>
    </div>
    <span className="sr-only">Markers show available records in the loaded frame only. Unmarked steps do not imply no activity. Saved replay makes no execution requests.</span>
  </section>;
}
