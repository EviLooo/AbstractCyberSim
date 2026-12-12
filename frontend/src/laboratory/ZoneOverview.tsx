import {ChevronLeft,Network as ZoneIcon} from 'lucide-react';
import type {LayoutZone} from './networkLayout';
import {shortZoneLabel} from './nodeLabels';
import type {ZoneActivity} from './recordedActivity';
import type {ZoneRelation} from './networkContext';

export type TopologyLevel='overview'|'devices';

export function ZoneNode({zone,x,y,hosts,basic,administrators,target,activity,changes,comparisonStep,open}: {
  zone:LayoutZone;x:number;y:number;hosts:number;basic:number;administrators:number;target:boolean;activity?:ZoneActivity;changes?:number;comparisonStep?:number;open:()=>void;
}) {
  const accessText=[basic?`${basic} basic access`:null,administrators?`${administrators} administrator access`:null].filter(Boolean).join(', ');
  const activityText=activity?`${activity.count} recorded ${activity.count===1?'proposal':'proposals'} targeting this zone at this step: ${[...activity.outcomes].map(([outcome,count])=>count+' '+outcome).join(', ')}`:null;
  const changeText=changes?`${changes} host ${changes===1?'access state differs':'access states differ'} from viewed step ${comparisonStep}`:null;
  const annotations=[activityText,changeText].filter(Boolean).join(' · ');
  const title=`${zone.label} · ${hosts} ${hosts===1?'host':'hosts'}${accessText?' · '+accessText:''}${target?' · recorded proposal target':''}${annotations?' · '+annotations:''}`;
  return <button type="button" className="r4-topology-zone" aria-label={`Open zone ${zone.label}: ${hosts} available ${hosts===1?'host':'hosts'}${accessText?', '+accessText:''}${target?', recorded proposal target':''}${annotations?', '+annotations:''}`} title={title}
    data-proposal-target={target||undefined} data-recorded-activity={activity?true:undefined} data-access-change={changes||undefined} style={{left:x,top:y}} onClick={open}>
    <span className="r4-topology-port"><ZoneIcon size={15} aria-hidden="true"/></span>
    <strong>{shortZoneLabel(zone.label)}</strong>
    <small>{hosts} {hosts===1?'host':'hosts'}{basic>0&&<span className="r4-zone-access basic" title={`${basic} hosts with basic access`}>{basic}</span>}{administrators>0&&<span className="r4-zone-access administrator" title={`${administrators} hosts with administrator access`}>{administrators}</span>}{activity&&<span className="r4-zone-activity" title={activityText??undefined}>{activity.count} act.</span>}{changes? <span className="r4-zone-change" title={changeText??undefined}>Δ{changes}</span>:null}</small>
  </button>;
}

type Props={zones:LayoutZone[];hosts:number;hasRelations:boolean;dense:boolean;level:TopologyLevel;focused:LayoutZone|undefined;
  canExpand:boolean;onLevel:(level:TopologyLevel)=>void;onBack:()=>void};

export default function ZoneOverview({zones,hosts,hasRelations,dense,level,focused,canExpand,onLevel,onBack}:Props) {
  const count=focused?`${hosts} ${hosts===1?'host':'hosts'}`:`${zones.length} ${zones.length===1?'zone':'zones'} · ${hosts} ${hosts===1?'host':'hosts'}`;
  return <div className="r4-topology-bar" role="group" aria-label={focused?'Zone detail controls':'Network topology levels'}>
    {focused?<><button type="button" className="r4-topology-back" aria-label={`All ${zones.length} available zones`} onClick={onBack}><ChevronLeft size={13} aria-hidden="true"/> All zones</button><strong title={focused.label}>{shortZoneLabel(focused.label)}</strong></>:
      <div className="r4-topology-switch" aria-label="Network detail level">
        <button type="button" aria-pressed={level==='overview'} onClick={()=>onLevel('overview')}>Topology</button>
        {canExpand&&<button type="button" aria-pressed={level==='devices'} onClick={()=>onLevel('devices')}>Devices</button>}
      </div>}
    <span className="r4-topology-count">{count}</span>
    {!focused&&dense&&level==='overview'&&<small className="r4-topology-hint">Open a zone to inspect devices</small>}
    {!focused&&dense&&level==='devices'&&<small className="r4-topology-hint">All devices · zoom or open a zone for detail</small>}
    {!focused&&!hasRelations&&<small className="sr-only">No inter-zone links recorded in this view</small>}
  </div>;
}

export function ZoneLinks({zones,relations,truth}:{zones:LayoutZone[];relations:ZoneRelation[];truth:boolean}) {
  const labels=new Map(zones.map(z=>[z.id,z.label]));
  return <details className="r4-zone-links"><summary>{truth?'Physical links':'Observed links'} · {relations.length}</summary>
      <div><strong>{truth?'Inter-zone connections saved in this frame':'Inter-zone probe observations in this lens'}</strong>
        <p>{truth?'A connection does not establish access.':'Arrows follow recorded probe direction. Observations can be failed, stale or reported; they do not establish access.'}</p>
        <ul>{relations.map(rel=><li key={JSON.stringify([rel.source,rel.target])}><span>{labels.get(rel.source)} {truth?'↔':'→'} {labels.get(rel.target)}</span><small>{rel.count} {truth?(rel.count===1?'connection':'connections'):(rel.count===1?'observation':'observations')}{rel.failed?` · ${rel.failed} timed out`:''}{rel.reported?` · ${rel.reported} reported`:''}{rel.stale?` · ${rel.stale} stale`:''}</small></li>)}</ul></div>
    </details>;
}
