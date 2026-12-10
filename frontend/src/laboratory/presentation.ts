import type {Action,Frame} from '../types';
import {projectNetwork} from '../projection';
import {nodeLabel,shortZoneLabel} from './nodeLabels';

// Presentation only. Raw saved values remain in the expandable record.
export const actionName=(value:string)=>value.replace(/([a-z])([A-Z])/g,'$1 $2');
export function actionOutcome(action:Action) {
  if(action.valid===false)return 'Rejected · not executed';
  if(action.valid!==true)return 'Validation not recorded';
  return ({TRUE:'Succeeded',FALSE:'Executed · failed',UNKNOWN:'Outcome unknown',IN_PROGRESS:'In progress'} as Record<string,string>)[action.outcome]??'Outcome not recorded';
}

// Resolve an explicit saved proposal target only in the current projected scope.
// A hidden native hostname must not reveal which observed address it belongs to.
export function visibleActionTarget(frame:Frame|null,view:string,action:Action|null):string|null {
  if(!frame||!action||(view!=='truth'&&action.actor!==view))return null;
  const target=action.proposal.target;
  if(typeof target!=='string'||!target)return null;
  const own=frame.private_views[view]?.native;
  const visible=projectNetwork(frame,view).hosts;
  const names=visible.filter(h=>h.id===target&&(view==='truth'||own?.known.hostname.includes(h.id)));
  if(names.length===1)return names[0].id;
  if(view!=='truth'&&!own?.known.ip_address.includes(target))return null;
  const addresses=visible.filter(h=>frame.truth.hosts.find(raw=>raw.id===h.id)?.interfaces.some(i=>String(i['IP Address'])===target));
  return addresses.length===1?addresses[0].id:null;
}

export function stepLabels(latest:number,current?:number):number[] {
  const max=Math.max(0,Math.floor(latest));
  if(max<=8)return Array.from({length:max+1},(_,i)=>i);
  const labels=[...new Set(Array.from({length:7},(_,i)=>Math.round(i*max/6)))];
  if(current===undefined||!Number.isInteger(current)||current<0||current>max)return labels;
  return [...new Set([...labels.filter(t=>t===current||Math.abs(t-current)/max>=.07),current])].sort((a,b)=>a-b);
}
export const stepPosition=(tick:number,latest:number)=>latest>0?Math.max(0,Math.min(100,tick/latest*100)):0;

// Use a scoped, unambiguous label; the raw proposal remains in saved fields.
export function actionTargetLabel(frame:Frame,view:string,action:Action):string {
  const target=action.proposal.target;
  if(!target)return 'Target not recorded';
  const id=visibleActionTarget(frame,view,action),projection=projectNetwork(frame,view);
  const host=projection.hosts.find(h=>h.id===id);
  if(!host)return target;
  const zone=projection.zones.find(z=>z.id===host.subnet);
  const label=nodeLabel(frame,view,host,zone?shortZoneLabel(zone.label):undefined).label;
  return label.includes(target)||!target.includes('.')?label:`${label} · ${target}`;
}
