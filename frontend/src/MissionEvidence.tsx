import type {Frame} from './types';
import {projectMission} from './missionProjection';
import {agentName} from './language';
import {includesActor} from './laboratory/caseScope';
import {projectNetwork} from './projection';
import {recordedHostSummary} from './laboratory/nodeLabels';
import {stepLabel} from './laboratory/presentation';
export default function MissionEvidence({frame,view,focus}:{frame:Frame|null;view:string;focus?:string|null}) {
  if(!frame || !['enterprise_cc4','enterprise_cc4_research'].includes(frame.engine_profile??''))return null;
  if(focus&&!includesActor(focus,view,focus))return <p>Mission records for this agent are outside the current knowledge lens.</p>;
  const scope=focus??view;
  const data=projectMission(frame,scope);
  const map=projectNetwork(frame,scope);
  const label=(id:string)=>recordedHostSummary(frame,scope,id,map);
  const labels=(ids:string[])=>ids.map(label).join(', ');
  const mission=data.progress;
  return <section className="mission-evidence"><div className="panel-heading"><h2>Mission progress at step {frame.tick}</h2><span>{focus?agentName(focus)+' · own recorded access':view==='truth'?'Access confirmed by the simulator':'Only this agent’s access'}</span></div>
    {mission && <><div className="mission-summary"><strong>{mission.status.replaceAll('_',' ')}</strong><span>Final hold {mission.hold_ticks} / {mission.required_hold_ticks} steps</span><span>{mission.deadline_tick===null?'No mission deadline':`Deadline: ${stepLabel(mission.deadline_tick)} · ${mission.remaining_ticks} steps remaining`}</span><span>{mission.reset_count} final-hold resets</span></div><progress aria-label="Confirmed mission hold" max={mission.required_hold_ticks} value={mission.hold_ticks}/>
      {mission.failure && <p className="error-text">{mission.failure.reason.replaceAll('_',' ')} · {stepLabel(mission.failure.tick)}{mission.failure.objective?` · ${mission.failure.objective}`:''}</p>}
      <div className="mission-objectives">{mission.objectives.map(o=><article key={o.id}><h3>{o.id} <span>{o.status.replaceAll('_',' ')}</span></h3><p>Targets: {labels(o.targets)}</p>{!!o.requires_privileged_hosts.length && <p>Requires current administrator access: {labels(o.requires_privileged_hosts)}</p>}<p>Consecutive hold {o.hold_ticks} / {o.required_hold_ticks} · best {o.best_hold_ticks} · resets {o.reset_count}{o.deadline_tick!==null?` · Deadline: ${stepLabel(o.deadline_tick)}`:''}</p>{!!o.missing_targets.length && <p className="field-hint">Missing target access: {labels(o.missing_targets)}</p>}{!!o.missing_prerequisites.length && <p className="field-hint">Missing prerequisite access: {labels(o.missing_prerequisites)}</p>}<details><summary>Saved mission objective</summary><pre>{JSON.stringify(o,null,2)}</pre></details></article>)}</div>
      {!!mission.events.length && <details><summary>Mission events this step ({mission.events.length})</summary><pre>{JSON.stringify(mission.events,null,2)}</pre></details>}
      <p className="field-hint">The simulator checks actual access after each step, including any defender response. Losing required access resets the stage counter. You choose how many steps access must last.</p>
    </>}
    {data.mode==='private' && <div className="mission-objectives"><p>This section shows only this agent’s recorded administrator access. It cannot confirm what the rest of the team has achieved.</p>{!data.requirements&&<p>Personal mission requirements not recorded.</p>}{data.requirements?.target_names.map(h=><p key={h}>{label(h)} · {data.owned.includes(h)?'this agent has administrator access':'this agent has no administrator access'}</p>)}<details><summary>Public mission requirements</summary><pre>{JSON.stringify(data.requirements,null,2)}</pre></details></div>}
    {data.mode==='truth' && !mission && <p className="field-hint">This older frame has no saved sustained-mission state.</p>}
  </section>;
}
