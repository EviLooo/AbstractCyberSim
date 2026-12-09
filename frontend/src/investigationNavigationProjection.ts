import type { Frame } from './types';
import { projectDecisions } from './decisionProjection';
import { indexedMessages } from './laboratory/caseScope';
export type RecordFamily='decision'|'action'|'inbox'|'research';
export type NavigationRecord={key:string;family:RecordFamily;actor:string;evidenceId?:string};
export type NavigationTarget={tab:0|1|2;keys:string[];explanation:string;citationId?:string;returnTo?:{tab:0|1;key:string}};
export const recordKey=(family:RecordFamily,index:number,ownerIndex?:number)=>`${family}-${ownerIndex??'frame'}-${index}`;
// Only current saved-frame records with an existing typed destination renderer.
// ResearchRecord IDs are one-to-many. Host/belief/raw JSON occurrences are not destinations.
export function navigationRecords(frame:Frame|null,view:string):NavigationRecord[] {
  if(!frame)return [];
  const rows:NavigationRecord[]=[];
  (frame.actions??[]).forEach((a,i)=>{if(view==='truth'||a.actor===view)rows.push({key:recordKey('action',i),family:'action',actor:a.actor});});
  if(frame.diagnostics)Object.entries(projectDecisions(frame,view).decisions).forEach(([actor,d],i)=>{
    if(d.actor===actor)rows.push({key:recordKey('decision',i),family:'decision',actor});
  });
  (indexedMessages(frame,view)??[]).forEach(({message:m,index})=>rows.push({key:recordKey('inbox',index),family:'inbox',actor:m.recipient}));
  if(frame.engine_profile==='enterprise_cc4_research')Object.entries(frame.private_views).filter(([actor])=>view==='truth'||actor===view).forEach(([actor,data],owner)=>{
    (data.research_evidence??[]).forEach((r,i)=>rows.push({key:recordKey('research',i,owner),family:'research',actor,evidenceId:r.evidence_id}));
  });
  return rows;
}
export function actorTarget(frame:Frame|null,view:string,actor:string,family:RecordFamily):NavigationTarget|null {
  if(!frame||!Object.hasOwn(frame.private_views,actor)||frame.private_views[actor].actor!==actor||actor==='Coordinator'||(view!=='truth'&&view!==actor))return null;
  const keys=navigationRecords(frame,view).filter(r=>r.family===family&&r.actor===actor).map(r=>r.key);
  return keys.length?{tab:family==='inbox'?1:family==='research'?2:0,keys,explanation:`Opened ${keys.length} available ${family==='inbox'?'message':family} records for ${actor}. Other records remain visible; saved frame only.`}:null;
}
export function citationTarget(frame:Frame|null,view:string,id:unknown):NavigationTarget|null {
  if(typeof id!=='string'||!id.length)return null;
  const keys=navigationRecords(frame,view).filter(r=>r.family==='research'&&r.evidenceId===id).map(r=>r.key);
  return keys.length?{tab:2,keys,citationId:id,explanation:`Opened ${keys.length} available research records with exact evidence ID ${id}. This is a recorded citation, not a causal inference.`}:null;
}
export function actorAvailability(frame:Frame,view:string,actor:string,family:RecordFamily):string {
  const data=frame.private_views[actor];
  const known=family==='action'?Array.isArray(frame.actions):family==='decision'?!!frame.diagnostics&&frame.decisions!==undefined:family==='inbox'?Array.isArray(view==='truth'?frame.messages:data?.inbox):frame.engine_profile==='enterprise_cc4_research'&&Array.isArray(data?.research_evidence);
  return known?'None available in this saved frame':'Not recorded in this view';
}
