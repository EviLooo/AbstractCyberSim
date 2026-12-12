import type {Action,Frame} from '../types';
import {agentName} from '../language';
import {includesActor,indexedMessages} from './caseScope';
import {actionName,actionOutcome} from './presentation';
import {recordedMapTarget} from './networkContext';
import type {projectNetwork} from '../projection';

type NetworkProjection=ReturnType<typeof projectNetwork>;
export type ZoneActivity={count:number;outcomes:Map<string,number>};
type AccessLevel='none'|'basic'|'administrator';

export function zoneActivity(frame:Frame,view:string,focus:string|null,map:NetworkProjection) {
  const zones=new Map<string,ZoneActivity>();
  const available=new Set(map.zones.map(zone=>zone.id));
  for(const action of frame.actions??[]){
    if(!includesActor(action.actor,view,focus))continue;
    const zone=recordedMapTarget(frame,view,action,map)?.zone;
    if(!zone||!available.has(zone))continue;
    const group=zones.get(zone)??{count:0,outcomes:new Map<string,number>()};
    const outcome=actionOutcome(action);
    group.count++;
    group.outcomes.set(outcome,(group.outcomes.get(outcome)??0)+1);
    zones.set(zone,group);
  }
  return zones;
}

export function recordedAccess(frame:Frame,view:string,focus:string|null,map:NetworkProjection) {
  const result=new Map<string,{zone:string;level:AccessLevel}>();
  if(view!=='truth'&&focus&&focus!==view)return result;
  const world=new Map(frame.truth.hosts.map(host=>[host.id,host]));
  const own=frame.private_views[view]?.native.sessions;
  for(const host of map.hosts){
    const sessions=view==='truth'?world.get(host.id)?.sessions?.filter(s=>s.agent.startsWith('Red_')&&(!focus||s.agent===focus))
      :own?.filter(s=>s.active===true&&s.hostname===host.id);
    if(!Array.isArray(sessions))continue;
    result.set(host.id,{zone:host.subnet,level:sessions.some(s=>s.privileged===true)?'administrator':sessions.length?'basic':'none'});
  }
  return result;
}

export function compareRecordedAccess(next:ReturnType<typeof recordedAccess>,prior:ReturnType<typeof recordedAccess>) {
  const changes=new Map<string,number>();
  for(const [host,{zone,level}] of next){
    const previous=prior.get(host);
    if(previous?.zone===zone&&previous.level!==level)changes.set(zone,(changes.get(zone)??0)+1);
  }
  return changes;
}

type AgentActivity={actions:Action[];delivered:number;pending:boolean;assignment?:string};
export function organizationActivity(frame:Frame,view:string) {
  const activity=new Map<string,AgentActivity>();
  const entry=(actor:string)=>{
    const existing=activity.get(actor);
    if(existing)return existing;
    const next:AgentActivity={actions:[],delivered:0,pending:false};
    activity.set(actor,next);
    return next;
  };
  for(const action of frame.actions??[])if(includesActor(action.actor,view))entry(action.actor).actions.push(action);
  for(const [actor,record] of Object.entries(frame.private_views)){
    if(includesActor(actor,view)&&record.native.pending_action)entry(actor).pending=true;
  }
  // Link counters remain their existing full-frame totals. These markers require
  // an explicit delivery timestamp matching the displayed step.
  for(const {message:m} of indexedMessages(frame,view)??[]) {
    if(m.status!=='delivered'||m.resolved_tick!==frame.tick)continue;
    for(const actor of new Set([m.sender,m.recipient]))if(includesActor(actor,view))entry(actor).delivered++;
  }
  if(view==='truth'){
    for(const [actor,assignment] of Object.entries(frame.coordinator?.assignments??{})){
      const goal='goal' in assignment&&typeof assignment.goal==='string'?assignment.goal:null;
      entry(actor).assignment=goal?goal.replaceAll('_',' '):assignment.action?actionName(assignment.action):'Assignment recorded';
      entry('Coordinator').assignment='Assignments in this saved frame';
    }
  }
  return activity;
}

export function agentActivityDescription(actor:string,record:AgentActivity|undefined) {
  if(!record)return `${agentName(actor)} · No activity recorded in this view`;
  return [agentName(actor),...record.actions.map(a=>`${actionName(a.proposal.action)} · ${actionOutcome(a)}`),
    record.pending?'Action in progress (saved pending state)':null,
    record.delivered?`${record.delivered} ${record.delivered===1?'delivery':'deliveries'} involving this agent at this step`:null,
    record.assignment?`Saved coordinator assignment: ${record.assignment}`:null].filter(Boolean).join(' · ');
}
