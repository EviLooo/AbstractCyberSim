import type {Frame} from '../types';
import {projectNetwork} from '../projection';

type Projection=ReturnType<typeof projectNetwork>;

export function nodeLabel(frame:Frame,view:string,host:Projection['hosts'][number],zone?:string,reference?:string){
  const [mapName]=host.label.split('\n');
  const known=view==='truth'?null:frame.private_views[view]?.native.known;
  const named=view==='truth'||known?.hostname.includes(host.id);
  const addresses=(frame.truth.hosts.find(raw=>raw.id===host.id)?.interfaces??[])
    .map(item=>item['IP Address']).filter((ip):ip is string=>typeof ip==='string'&&ip.length>0&&(view==='truth'||!!known?.ip_address.includes(ip)));
  const name=!named&&reference&&addresses.includes(reference)?reference:mapName;
  const address=named?(reference&&addresses.includes(reference)?reference:addresses.find(ip=>ip!==name)):undefined;
  const base=[name,zone,address===name?null:address].filter(Boolean).join(' · ');
  return {name,zone,addresses:[...new Set(addresses)],label:base,id:named?host.id:null};
}

export function shortZoneLabel(label:string) {
  const name=label.split(' / ')[0];
  if(name==='OBSERVED ADDRESSES · SUBNET UNKNOWN')return 'Observed addresses';
  return /^[A-Z ]+$/.test(name)?name.replace(/[A-Z][A-Z]+/g,word=>word[0]+word.slice(1).toLowerCase()):name;
}

// Only exact, unambiguous identifiers already visible in the active lens.
export function resolveHostReference(frame:Frame,view:string,reference:unknown,map:Projection=projectNetwork(frame,view)){
  if(typeof reference!=='string'||!reference)return null;
  const known=view==='truth'?null:frame.private_views[view]?.native.known;
  if(view!=='truth'&&!known)return null;
  const addressAllowed=view==='truth'||known?.ip_address.includes(reference);
  const addressHosts=new Set(addressAllowed?frame.truth.hosts.filter(host=>host.interfaces.some(i=>i['IP Address']===reference)).map(host=>host.id):[]);
  const matches=map.hosts.filter(host=>addressHosts.has(host.id)||(host.id===reference&&(view==='truth'||known?.hostname.includes(reference))));
  if(matches.length!==1)return null;
  const host=matches[0],zone=map.zones.find(zone=>zone.id===host.subnet);
  return {key:host.id,subnet:host.subnet,...nodeLabel(frame,view,host,zone?shortZoneLabel(zone.label):undefined,reference)};
}

export function hostSummary(identity:Pick<ReturnType<typeof nodeLabel>,'name'|'zone'>) {
  return [identity.name,identity.zone].filter(Boolean).join(' · ');
}

const compactAgentZones=new Map([
  ['Public Access Zone','Public Access'],
  ['Restricted Zone A','Restricted A'],
  ['Restricted Zone B','Restricted B'],
  ['Operational Zone A','Operational A'],
  ['Operational Zone B','Operational B'],
  ['Contractor Network','Contractor'],
]);

// Only shorten names already resolved in the current lens. Private CIDRs
// stay verbatim, and a colliding alias must not identify two different zones.
export function compactAgentTarget(identity:Pick<ReturnType<typeof nodeLabel>,'name'|'zone'>,view:string,zones:Projection['zones']) {
  if(!identity.zone)return null;
  const alias=view==='truth'?compactAgentZones.get(identity.zone):undefined;
  const zone=alias&&!zones.some(entry=>shortZoneLabel(entry.label)===alias)?alias:identity.zone;
  const name=identity.name.replace(/^(SERVER|USER) (\d+)$/,(_,kind:string,index:string)=>`${kind[0]}${kind.slice(1).toLowerCase()} ${index}`);
  return {name,zone,shortenedZone:zone!==identity.zone};
}

export function recordedHostSummary(frame:Frame,view:string,reference:string|null|undefined,map?:Projection) {
  const identity=resolveHostReference(frame,view,reference,map);
  return identity?hostSummary(identity):reference||'Not recorded';
}
