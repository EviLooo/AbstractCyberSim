import type {Action,Frame} from '../types';
import {projectNetwork} from '../projection';
import {recordedHostSummary,resolveHostReference} from './nodeLabels';

// Presentation only. Raw saved values remain in the expandable record.
export const actionName=(value:string)=>value.replace(/([a-z])([A-Z])/g,'$1 $2');
export function actionOutcome(action:Action) {
  if(action.valid===false)return 'Rejected · not executed';
  if(action.valid!==true)return 'Validation not recorded';
  return ({TRUE:'Succeeded',FALSE:'Executed · failed',UNKNOWN:'Outcome unknown',IN_PROGRESS:'In progress'} as Record<string,string>)[action.outcome]??'Outcome not recorded';
}

// Resolve an explicit saved proposal target only in the current projected scope.
// A hidden native hostname must not reveal which observed address it belongs to.
export function visibleActionTarget(frame:Frame|null,view:string,action:Action|null,map?:ReturnType<typeof projectNetwork>):string|null {
  if(!frame||!action||(view!=='truth'&&action.actor!==view))return null;
  return resolveHostReference(frame,view,action.proposal.target,map)?.key??null;
}

export function stepLabels(latest:number,current?:number):number[] {
  const max=Math.max(0,Math.floor(latest));
  if(max<=8)return Array.from({length:max+1},(_,i)=>i);
  const labels=[...new Set(Array.from({length:7},(_,i)=>Math.round(i*max/6)))];
  if(current===undefined||!Number.isInteger(current)||current<0||current>max)return labels;
  return [...new Set([...labels.filter(t=>t===current||Math.abs(t-current)/max>=.07),current])].sort((a,b)=>a-b);
}
export const stepPosition=(tick:number,latest:number)=>latest>0?Math.max(0,Math.min(100,tick/latest*100)):0;
export const stepLabel=(value:unknown)=>typeof value==='number'&&Number.isSafeInteger(value)&&value>=0?`Step ${value}`:'Not recorded';

// Use a scoped, unambiguous label; the raw proposal remains in saved fields.
export function actionTargetLabel(frame:Frame,view:string,action:Action,map?:ReturnType<typeof projectNetwork>):string {
  const target=action.proposal.target;
  if(!target)return 'Target not recorded';
  if(view!=='truth'&&action.actor!==view)return 'Target not available in this lens';
  return recordedHostSummary(frame,view,target,map);
}
