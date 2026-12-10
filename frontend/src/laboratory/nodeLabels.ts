import type {Frame} from '../types';
import type {projectNetwork} from '../projection';

type Projection=ReturnType<typeof projectNetwork>;

export function nodeLabel(frame:Frame,view:string,host:Projection['hosts'][number],zone?:string){
  const [name]=host.label.split('\n');
  const known=view==='truth'?null:frame.private_views[view]?.native.known;
  const addresses=(frame.truth.hosts.find(raw=>raw.id===host.id)?.interfaces??[])
    .map(item=>item['IP Address']).filter((ip):ip is string=>typeof ip==='string'&&ip.length>0&&(view==='truth'||!!known?.ip_address.includes(ip)));
  const base=[name,zone,addresses.find(ip=>ip!==name)].filter(Boolean).join(' · ');
  return {name,zone,addresses:[...new Set(addresses)],label:base,id:view==='truth'||known?.hostname.includes(host.id)?host.id:null};
}

export function shortZoneLabel(label:string) {
  const name=label.split(' / ')[0];
  if(name==='OBSERVED ADDRESSES · SUBNET UNKNOWN')return 'Observed addresses';
  return /^[A-Z ]+$/.test(name)?name.replace(/[A-Z][A-Z]+/g,word=>word[0]+word.slice(1).toLowerCase()):name;
}
