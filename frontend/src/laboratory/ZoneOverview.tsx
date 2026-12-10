import {ChevronLeft,Network as ZoneIcon} from 'lucide-react';
import type {LayoutZone} from './networkLayout';
import type {ZoneRelation} from './networkContext';

export type TopologyLevel='overview'|'devices';

export function shortZoneLabel(label:string) {
  const name=label.split(' / ')[0];
  if(name==='OBSERVED ADDRESSES · SUBNET UNKNOWN')return 'Observed addresses';
  return /^[A-Z ]+$/.test(name)?name.replace(/[A-Z][A-Z]+/g,word=>word[0]+word.slice(1).toLowerCase()):name;
}

export function ZoneNode({zone,x,y,hosts,basic,administrators,target,open}: {
  zone:LayoutZone;x:number;y:number;hosts:number;basic:number;administrators:number;target:boolean;open:()=>void;
}) {
  const accessText=[basic?`${basic} basic access`:null,administrators?`${administrators} administrator access`:null].filter(Boolean).join(', ');
  const title=`${zone.label} · ${hosts} ${hosts===1?'host':'hosts'}${accessText?' · '+accessText:''}${target?' · recorded proposal target':''}`;
  return <button type="button" className="r4-topology-zone" aria-label={`Open zone ${zone.label}: ${hosts} available ${hosts===1?'host':'hosts'}${accessText?', '+accessText:''}${target?', recorded proposal target':''}`} title={title}
    data-proposal-target={target||undefined} style={{left:x,top:y}} onClick={open}>
    <span className="r4-topology-port"><ZoneIcon size={15} aria-hidden="true"/></span>
    <strong>{shortZoneLabel(zone.label)}</strong>
    <small>{hosts} {hosts===1?'host':'hosts'}{basic>0&&<span className="r4-zone-access basic" title={`${basic} hosts with basic access`}>{basic}</span>}{administrators>0&&<span className="r4-zone-access administrator" title={`${administrators} hosts with administrator access`}>{administrators}</span>}</small>
  </button>;
}

type Props={zones:LayoutZone[];hosts:number;relations:ZoneRelation[];truth:boolean;level:TopologyLevel;focused:LayoutZone|undefined;
  canExpand:boolean;onLevel:(level:TopologyLevel)=>void;onBack:()=>void};

export default function ZoneOverview({zones,hosts,relations,truth,level,focused,canExpand,onLevel,onBack}:Props) {
  const labels=new Map(zones.map(z=>[z.id,z.label]));
  const count=focused?`${hosts} ${hosts===1?'host':'hosts'}`:`${zones.length} ${zones.length===1?'zone':'zones'} · ${hosts} ${hosts===1?'host':'hosts'}`;
  return <div className="r4-topology-bar" role="group" aria-label={focused?'Zone detail controls':'Network topology levels'}>
    {focused?<><button type="button" className="r4-topology-back" aria-label={`All ${zones.length} available zones`} onClick={onBack}><ChevronLeft size={13} aria-hidden="true"/> All zones</button><strong title={focused.label}>{shortZoneLabel(focused.label)}</strong></>:
      <div className="r4-topology-switch" aria-label="Network detail level">
        <button type="button" aria-pressed={level==='overview'} onClick={()=>onLevel('overview')}>Topology</button>
        <button type="button" aria-pressed={level==='devices'} disabled={!canExpand} title={canExpand?'Show scoped devices together':'This graph is dense. Open a zone to see its devices.'} onClick={()=>onLevel('devices')}>Devices</button>
      </div>}
    <span className="r4-topology-count">{count}</span>
    {!focused&&relations.length>0&&<details className="r4-zone-links"><summary>{truth?'Physical links':'Observed links'} · {relations.length}</summary>
      <div><strong>{truth?'Inter-zone connections saved in this frame':'Inter-zone probe observations in this lens'}</strong>
        <p>{truth?'A connection does not establish access.':'Arrows follow recorded probe direction. Observations can be failed, stale or reported; they do not establish access.'}</p>
        <ul>{relations.map(rel=><li key={JSON.stringify([rel.source,rel.target])}><span>{labels.get(rel.source)} {truth?'↔':'→'} {labels.get(rel.target)}</span><small>{rel.count} {truth?(rel.count===1?'connection':'connections'):(rel.count===1?'observation':'observations')}{rel.failed?` · ${rel.failed} timed out`:''}{rel.reported?` · ${rel.reported} reported`:''}{rel.stale?` · ${rel.stale} stale`:''}</small></li>)}</ul></div>
    </details>}
    {!focused&&!relations.length&&<small className="r4-topology-absence">No inter-zone links recorded in this view</small>}
  </div>;
}
