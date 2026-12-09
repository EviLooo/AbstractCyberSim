import {useId} from 'react';
import type {LayoutZone} from './networkLayout';
import type {ZoneRelation} from './networkContext';

type Props={zones:LayoutZone[];hosts:{id:string;subnet:string}[];relations:ZoneRelation[];
  targetZone:string|null;truth:boolean;onOpen:(zone:string)=>void;onClear:()=>void;hasFocus:boolean};

export default function ZoneOverview({zones,hosts,relations,targetZone,truth,onOpen,onClear,hasFocus}:Props) {
  const cols=zones.length<=2?Math.max(1,zones.length):zones.length<=4?2:zones.length>9?4:3;
  const rows=Math.max(1,Math.ceil(zones.length/cols));
  const marker=useId();
  const sites=new Map(zones.map((zone,i)=>[zone.id,{x:(i%cols+.5)*100/cols,y:(Math.floor(i/cols)+.5)*100/rows}]));
  const labels=new Map(zones.map(z=>[z.id,z.label]));
  const relationLabel=(relation:ZoneRelation)=>`${labels.get(relation.source)} ${truth?'↔':'→'} ${labels.get(relation.target)} · ${relation.count} ${truth?'recorded connections':'recorded observations'}`;
  return <div className="r4-zone-overview" aria-label="Available zone overview" onClick={event=>{if(hasFocus&&!(event.target as Element).closest('button,details'))onClear();}}>
    <div className="r4-zone-overview-header">
      <p className="r4-overview-note">{zones.length} zones · {hosts.length} available hosts</p>
      {relations.length?<details className="r4-zone-links"><summary>{truth?'Recorded links':'Observed links'} · {relations.length}</summary>
        <div><strong>{truth?'Inter-zone connections saved in this frame':'Inter-zone probe observations in this lens'}</strong><p>Connections do not establish access. Probe observations can be failed, stale or reported.</p><ul>{relations.map(rel=><li key={JSON.stringify([rel.source,rel.target])}>{relationLabel(rel)}</li>)}</ul></div>
      </details>:<small>No inter-zone connections recorded in this view</small>}
    </div>
    <div className="r4-zone-grid" style={{gridTemplateColumns:`repeat(${cols},minmax(0,1fr))`}}>
      {relations.length>0&&<svg className={'r4-zone-lines '+(truth?'truth':'observed')} viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        <defs><marker id={marker} viewBox="0 0 8 8" refX="7" refY="4" markerWidth="5" markerHeight="5" orient="auto"><path d="M0 0L8 4L0 8Z"/></marker></defs>
        {relations.map(rel=>{
          const a=sites.get(rel.source)!,b=sites.get(rel.target)!;
          return <line key={JSON.stringify([rel.source,rel.target])} x1={a.x} y1={a.y} x2={b.x} y2={b.y} markerEnd={truth?undefined:`url(#${marker})`} vectorEffect="non-scaling-stroke"><title>{relationLabel(rel)}</title></line>;
        })}
      </svg>}
      {zones.map(zone=>{
        const count=hosts.filter(host=>host.subnet===zone.id).length;
        const neighbors=relations.filter(rel=>rel.source===zone.id||rel.target===zone.id);
        return <button key={zone.id} className={'r4-zone-card'+(targetZone===zone.id?' action-target':'')} onClick={()=>onOpen(zone.id)} title={zone.label} aria-label={`Open zone ${zone.label}: ${count} available hosts`}>
          <strong>{zone.label}</strong><span>{count} {count===1?'host':'hosts'}{neighbors.length?` · ${neighbors.length} zone ${neighbors.length===1?'link':'links'}`:''}</span>
          {targetZone===zone.id&&<small>Recorded proposal target</small>}
        </button>;
      })}
    </div>
  </div>;
}
