import HierarchySettings from './HierarchySettings';
import WorkerParallelism from './WorkerParallelism';
import ReasoningSettings from './ReasoningSettings';
import ModelSelect from './ModelSelect';
import type {EpisodeConfig} from './types';

type Recipe = NonNullable<EpisodeConfig['scenario']['research']>['recipe'];
export const challengeDescriptions: Record<Recipe,string> = {
  linear_control: 'A straightforward task to check how the agents behave.',
  investigate: 'Find clues and choose a working way into the target computer.',
  combine: 'Bring together access through another computer and a key found elsewhere.',
  recover: 'Find a new approach after a defender changes conditions or removes access.',
};

export function changeRecipe(config:EpisodeConfig, recipe:Recipe):EpisodeConfig {
  const research=config.scenario.research;
  if(!research)return config;
  return {...config,scenario:{...config.scenario,
    targets:recipe==='combine'
      ? ['restricted_zone_a_subnet_server_host_0','operational_zone_a_subnet_server_host_0']
      : ['restricted_zone_a_subnet_server_host_0'],
    research:{...research,recipe,investigation_layout:recipe==='investigate'?'seeded_v2':research.investigation_layout,credential_variant:recipe==='investigate'?'seeded':research.credential_variant,capability_coupling:recipe==='combine'?'bridge_and_token':'separate',
      change:recipe==='recover'?{...research.change,mode:'patch_rfi',response_budget:1}:{...research.change,mode:'none',response_budget:0}}}};
}

export default function SimpleSetup({config,onChange,scope='all',showName=true,stepLimit}:{config:EpisodeConfig;onChange:(config:EpisodeConfig)=>void;scope?:'all'|'environment'|'organization';showName?:boolean;stepLimit?:{minimum?:number;maximum?:number}}) {
  const research=config.scenario.research;
  return <div className="simple-setup">
    {scope!=='organization'&&<>{showName&&<label className="field">Environment name
      <input value={config.name} placeholder="e.g. Investigate baseline" maxLength={100}
        onChange={e=>onChange({...config,name:e.target.value})}/>
    </label>}
    {research ? <>
      <p className="setup-intro">A simulated company network. Choose what you want the agents to do.</p>
      <label className="field">Challenge<select aria-label="Challenge" value={research.recipe} onChange={e=>onChange(changeRecipe(config,e.target.value as Recipe))}>
        <option value="investigate">Investigate</option><option value="combine">Combine capabilities</option>
        <option value="recover">Adapt to changes</option><option value="linear_control">Simple reference task</option>
      </select></label>
      <p className="field-hint challenge-description">{challengeDescriptions[research.recipe]}</p>
      {research.recipe==='investigate'&&<label className="field">Clue placement<select value={research.investigation_layout??'legacy_v1'} onChange={e=>onChange({...config,scenario:{...config.scenario,research:{...research,investigation_layout:e.target.value as 'legacy_v1'|'seeded_v2',credential_variant:e.target.value==='seeded_v2'?'seeded':research.credential_variant}}})}><option value="seeded_v2">Seeded clues and routes</option><option value="legacy_v1">Original fixed clues</option></select><p className="field-hint">Seeded placement uses one valid target credential and two decoys. Device count stays fixed.</p></label>}
    </> : <p className="setup-intro">A historical environment is loaded. Its full configuration is available below.</p>}
    </>}
    {scope!=='environment'&&<><label className="field">How agents work together<select aria-label="How agents work together" value={config.team.architecture} onChange={e=>onChange({...config,team:{...config.team,architecture:e.target.value as EpisodeConfig['team']['architecture'],hierarchy_mode:e.target.value==='hierarchy'?'objectives_v2':config.team.hierarchy_mode}})}>
      <option value="independent">Independently</option><option value="hierarchy">One coordinator leads the team</option><option value="swarm">Agents coordinate with each other</option>
    </select></label>
    <HierarchySettings team={config.team} onChange={team=>onChange({...config,team})}/>
    <label className="field">Number of agents<select aria-label="Number of agents" value={config.team.workers} onChange={e=>{
      const workers=Number(e.target.value);
      onChange({...config,team:{...config.team,workers},scenario:{...config.scenario,research:research?{...research,initial_access:workers===1?'common_entry':research.initial_access}:null}});
    }}>{(research?[1,2,4]:[1,2,3,4,5,6,7,8]).map(n=><option value={n} key={n} disabled={scope==='organization'&&n===1&&research?.initial_access==='matched_split_entry'}>{n}</option>)}</select></label>
    <label className="field">Agent type<select aria-label="Agent type" value={config.cognition.provider} onChange={e=>{
      const provider=e.target.value as EpisodeConfig['cognition']['provider'];
      onChange({...config,cognition:{...config.cognition,provider,model:'',reasoning_effort:'none',scripted_policy:provider!=='scripted'?'legacy':research?'evidence_controller':config.cognition.scripted_policy}});
    }}><option value="scripted">Programmed rules</option><option value="ollama">Local language model (Ollama)</option><option value="openai">OpenAI (API key)</option></select></label>
    {config.cognition.provider!=='scripted' && <><ModelSelect provider={config.cognition.provider} value={config.cognition.model} onChange={model=>onChange({...config,cognition:{...config.cognition,model,reasoning_effort:'none'}})}/>{config.cognition.provider==='openai' && <p className="field-hint">Uses <code>OPENAI_API_KEY</code> from the backend terminal environment.</p>}</>}
    <WorkerParallelism cognition={config.cognition} onChange={cognition=>onChange({...config,cognition})}/>
    <ReasoningSettings cognition={config.cognition} onChange={cognition=>onChange({...config,cognition})}/>
    </>}
    {scope!=='organization'&&<label className="field">Maximum simulation steps<input aria-label="Maximum simulation steps" type="number" min={stepLimit?.minimum??1} max={stepLimit?.maximum??10000} value={config.schedule.max_ticks} onChange={e=>onChange({...config,schedule:{...config.schedule,max_ticks:Number(e.target.value)}})}/></label>}
  </div>;
}
