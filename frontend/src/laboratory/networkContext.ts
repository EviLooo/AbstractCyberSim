import type {Action,Frame} from '../types';
import {projectNetwork} from '../projection';
import {visibleActionTarget} from './presentation';
import {includesActor} from './caseScope';

type NetworkProjection=ReturnType<typeof projectNetwork>;
export type VisibleTarget={host:string|null;zone:string|null};

export function recordedMapTarget(frame:Frame|null,view:string,action:Action|null):VisibleTarget|null {
  const target=action?.proposal.target;
  if(!frame||!action||!target||!includesActor(action.actor,view))return null;
  const map=projectNetwork(frame,view);
  const host=visibleActionTarget(frame,view,action);
  if(host)return {host,zone:map.hosts.find(node=>node.id===host)!.subnet};
  if(view!=='truth'&&!frame.private_views[view]?.native.known.subnet.includes(target))return null;
  const zones=map.zones.filter(z=>z.id===target||(view==='truth'&&frame.truth.subnets.some(s=>s.id===z.id&&s.cidr===target)));
  return zones.length===1?{host:null,zone:zones[0].id}:null;
}

export function focusedAction(frame:Frame|null,view:string,focus:string|null) {
  if(!focus)return null;
  const actions=(frame?.actions??[]).filter(a=>includesActor(a.actor,view,focus));
  const targets=new Set(actions.map(a=>a.proposal.target).filter(Boolean));
  // Several distinct proposals are not one unambiguous map target.
  return targets.size===1?actions.find(a=>a.proposal.target===targets.values().next().value)??null:null;
}

export function focusedAccess(frame:Frame,view:string,focus:string|null,hosts:NetworkProjection['hosts']) {
  const access=new Map<string,{label:string;color:string}>();
  if(!focus||!includesActor(focus,view))return access;
  const actorSessions=frame.private_views[view]?.native.sessions;
  const world=new Map(frame.truth.hosts.map(host=>[host.id,host]));
  for(const host of hosts){
    const sessions=view==='truth'
      ?world.get(host.id)?.sessions?.filter(s=>s.agent===focus)
      :actorSessions?.filter(s=>s.active===true&&s.hostname===host.id);
    const privilege=sessions?.some(s=>s.privileged===true);
    const state=!Array.isArray(sessions)?{label:'Access not recorded',color:'#d9dee2'}:
      privilege?{label:'Administrator access',color:'#a74327'}:
      sessions.length?{label:'Basic access',color:'#e9a164'}:
      {label:'No recorded active session',color:'#becbc8'};
    access.set(host.id,state);
  }
  return access;
}

export type ZoneRelation={source:string;target:string;count:number};

// Aggregate only explicit edges already authorized by the current map projection.
export function zoneRelations(map:NetworkProjection,directed:boolean):ZoneRelation[] {
  const zones=new Set(map.zones.map(z=>z.id));
  const byHost=new Map(map.hosts.map(h=>[h.id,h.subnet]));
  const seen=new Set<string>(),groups=new Map<string,ZoneRelation>();
  for(const edge of map.edges){
    const left=byHost.get(edge.source),right=byHost.get(edge.target);
    if(!left||!right||left===right||!zones.has(left)||!zones.has(right)||seen.has(edge.id))continue;
    seen.add(edge.id);
    const [source,target]=directed?[left,right]:[left,right].sort();
    const key=JSON.stringify([source,target]),existing=groups.get(key);
    if(existing)existing.count+=1;
    else groups.set(key,{source,target,count:1});
  }
  return [...groups.values()];
}
