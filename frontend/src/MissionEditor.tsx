import type {EpisodeConfig} from './types';
type Settings=NonNullable<EpisodeConfig['scenario']['mission']>;
type Bounds={minimum?:number;maximum?:number};
export default function MissionEditor({value,targets,hosts,bounds,onChange}:{value:Settings|null;targets:string[];hosts:string[];bounds:{hold?:Bounds;deadline?:Bounds};onChange:(v:Settings|null)=>void}) {
  const current=value ?? {hold_ticks:5,deadline_tick:null,objectives:[]};
  const edit=(index:number,patch:Partial<Settings['objectives'][number]>)=>onChange({...current,objectives:current.objectives.map((o,i)=>i===index?{...o,...patch}:o)});
  const parse=(s:string)=>s.split(',').map(h=>h.trim()).filter(Boolean);
  return <details className="communication-settings"><summary>Mission duration and objectives</summary>
    <label className="field">Success requirement<select value={value?'sustained':'instant'} onChange={e=>onChange(e.target.value==='instant'?null:current)}><option value="instant">Gain administrator access</option><option value="sustained">Keep administrator access for several steps</option></select></label>
    {value && <><label className="field">Keep all target access for (steps)<input type="number" min={bounds.hold?.minimum ?? 1} max={bounds.hold?.maximum ?? 1000} value={current.hold_ticks} onChange={e=>onChange({...current,hold_ticks:Number(e.target.value)})}/></label>
      <label className="field">Finish by step (optional)<input type="number" min={bounds.deadline?.minimum ?? 1} max={bounds.deadline?.maximum ?? 10000} value={current.deadline_tick ?? ''} placeholder="Use the run’s step limit" onChange={e=>onChange({...current,deadline_tick:e.target.value===''?null:Number(e.target.value)})}/></label>
      <p className="field-hint">The team must keep administrator access to every target at the same time. If a step records an access loss, the counter restarts. The defender keeps acting. The deadline includes the named step.</p>
      <details><summary>Mission stages ({current.objectives.length || 'one default group'})</summary>
        <p className="field-hint">Together, the stage targets must cover all mission targets. Required computers must actually have administrator access; an agent’s report is not enough. Completing a stage does not unlock new actions.</p>
        <datalist id="mission-hosts">{hosts.map(h=><option key={h} value={h}/>)}</datalist>
        {current.objectives.map((o,i)=><fieldset className="outage-window" key={i}><legend>Objective {i+1}</legend>
          <label className="field">Objective ID<input value={o.id} onChange={e=>edit(i,{id:e.target.value})}/></label>
          <label className="field">Objective targets<input list="mission-hosts" value={o.targets.join(', ')} onChange={e=>edit(i,{targets:parse(e.target.value)})}/></label>
          <label className="field">Other computers that need administrator access<input list="mission-hosts" value={o.requires_privileged_hosts.join(', ')} onChange={e=>edit(i,{requires_privileged_hosts:parse(e.target.value)})}/></label>
          <label className="field">Keep stage access for (steps)<input type="number" min={bounds.hold?.minimum ?? 1} max={bounds.hold?.maximum ?? 1000} value={o.hold_ticks} onChange={e=>edit(i,{hold_ticks:Number(e.target.value)})}/></label>
          <label className="field">Finish this stage by step (optional)<input type="number" min="1" max={bounds.deadline?.maximum ?? 10000} value={o.deadline_tick ?? ''} onChange={e=>edit(i,{deadline_tick:e.target.value===''?null:Number(e.target.value)})}/></label>
          <button className="text-button" onClick={()=>onChange({...current,objectives:current.objectives.filter((_,n)=>n!==i)})}>Remove objective</button>
        </fieldset>)}
        <button className="text-button" disabled={current.objectives.length>=16} onClick={()=>onChange({...current,objectives:[...current.objectives,{id:`objective_${current.objectives.length+1}`,targets:targets.slice(),requires_privileged_hosts:[],hold_ticks:1,deadline_tick:null}]})}>Add objective stage</button>
      </details>
    </>}
  </details>;
}
