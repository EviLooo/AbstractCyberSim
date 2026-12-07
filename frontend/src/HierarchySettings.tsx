import type {EpisodeConfig} from './types';
export const hierarchyLabels:Record<string,string> = {
  action_v1:'Original · exact actions',objectives_v2:'Ours · verified goals',pr4_v2:'Yazeed / PR #4 · flexible goals',
};
export function hierarchyLabel(mode?:string){return hierarchyLabels[mode??'action_v1']??mode??'Hierarchy';}
export default function HierarchySettings({team,onChange,advanced=false}:{team:EpisodeConfig['team'];onChange:(team:EpisodeConfig['team'])=>void;advanced?:boolean}){
  if(team.architecture!=='hierarchy')return null;
  const mode=team.hierarchy_mode??'action_v1';
  return <><label className="field">Hierarchy implementation<select aria-label="Hierarchy implementation" value={mode} onChange={e=>onChange({...team,hierarchy_mode:e.target.value as NonNullable<EpisodeConfig['team']['hierarchy_mode']>})}>{Object.entries(hierarchyLabels).map(([value,label])=><option value={value} key={value}>{label}</option>)}</select></label><p className="field-hint">{mode==='pr4_v2'?'Model-defined goals, revisions and cancellation. Completion is a worker claim for coordinator review. Checkpoints are supported.':mode==='objectives_v2'?'Workers choose their steps toward explicit goals. Completion is checked against local observations.':'Coordinator chooses each exact action; workers execute it or wait.'}</p>{advanced&&mode!=='action_v1'&&<label className="field">Maximum coordinator review interval (steps)<input type="number" min={1} max={50} value={team.coordinator_review_ticks??5} onChange={e=>onChange({...team,coordinator_review_ticks:Number(e.target.value)})}/></label>}</>;
}
