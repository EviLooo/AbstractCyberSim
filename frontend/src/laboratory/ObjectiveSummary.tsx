import type {Frame} from '../types';
import {resolveHostReference} from './nodeLabels';
import RecordedHostFields from './RecordedHostFields';

type WorkerObjective=NonNullable<Frame['objective_workers']>[string];
type HostMap=Parameters<typeof resolveHostReference>[3];
type Props={frame:Frame;view:string;state:WorkerObjective|undefined;map?:HostMap};

// Typed goals documented in docs/research/HIERARCHY_OBJECTIVES.md.
const goalLabels=new Map<string,string>([
  ['gain_access','Gain access to'],['privileged_access','Gain administrator access to'],
  ['inspect_artifacts','Inspect local artifacts on'],['investigate_host','Inspect local artifacts on'],
  ['assess_services','Assess services on'],['establish_pivot','Establish a pivot through'],['discover_subnet','Discover hosts in'],
]);

export function ObjectiveSummary({frame,view,state,map,shownHost}:Props&{shownHost?:string|null}) {
  const goal=state?.objective;
  if(!goal)return <>{state?'Waiting for a delivered objective':'Objective not recorded'}</>;
  const identity=resolveHostReference(frame,view,goal.target,map);
  const target=identity?.name??(goal.target||'Target not recorded');
  const label=goalLabels.get(goal.goal);
  // Only omit a repeated zone when this lens already displays the same named host above.
  const zone=identity?.id&&identity.id===shownHost?null:identity?.zone;
  return <>{label?`${label} ${target}`:`${goal.goal||'Goal not recorded'} · ${target}`}{zone&&<small className="r4-goal-zone">{zone}</small>}</>;
}

export function ObjectiveRecordFields({frame,view,state,map}:Props) {
  const objective=state?.objective;
  return <>
    {state?.objective_id&&<small>Objective ID: <code>{state.objective_id}</code></small>}
    {objective&&<><small>Saved goal: <code>{objective.goal||'Not recorded'}</code></small><RecordedHostFields frame={frame} view={view} reference={objective.target} label="Goal target" map={map}/></>}
  </>;
}
