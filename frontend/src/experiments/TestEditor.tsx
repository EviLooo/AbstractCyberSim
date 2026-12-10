import {Plus,Trash2} from 'lucide-react';
import SimpleSetup from '../SimpleSetup';
import EpisodeSettings from '../EpisodeSettings';
import type {EpisodeSchema,SettingsProfile} from '../EpisodeSettings';
import type {EpisodeConfig} from '../types';
import {displayName} from '../language';
import {organization,organizationConfig} from './types';
import type {Organization,PlannedTest} from './types';
import type {Stage} from './flow';
import TeamDiagram from './TeamDiagram';

export default function TestEditor({test,stage,onChange,profiles,episodeSchema}:{test:PlannedTest;stage:Stage;onChange:(t:PlannedTest)=>void;profiles:SettingsProfile[];episodeSchema?:EpisodeSchema}) {
  function updateEnvironment(environment:EpisodeConfig) {
    const changed=environment.scenario.profile!==test.environment.scenario.profile;
    onChange({...test,environment,organizations:changed?test.organizations.map(o=>({...o,
      team:{...environment.team,architecture:o.team.architecture,hierarchy_mode:o.team.hierarchy_mode,coordinator_review_ticks:o.team.coordinator_review_ticks},communication:structuredClone(environment.communication),
      cognition:structuredClone(environment.cognition),schedule_mode:environment.schedule.mode})):test.organizations});
  }
  function updateOrganization(id:string,config:EpisodeConfig) {
    onChange({...test,organizations:test.organizations.map(o=>o.id===id?{...o,team:config.team,communication:config.communication,cognition:config.cognition,schedule_mode:config.schedule.mode}:o)});
  }
  function updateOrg(id:string,patch:Partial<Organization>) {onChange({...test,organizations:test.organizations.map(o=>o.id===id?{...o,...patch}:o)});}
  if(stage==='environment')return <div className="test-stage environment-stage">
    <label className="field">Test name<input maxLength={100} value={test.name} onChange={e=>onChange({...test,name:e.target.value})}/></label>
    <SimpleSetup showName={false} scope="environment" stepLimit={episodeSchema?.$defs?.ScheduleConfig?.properties?.max_ticks} config={test.environment} onChange={updateEnvironment}/>
    <div className="plain-notice"><strong>One shared challenge</strong><p>All {test.organizations.length} teams in this test use these environment and mission settings. Only the team settings can differ.</p></div>
    <details className="advanced-settings"><summary>More environment settings</summary><div className="advanced-settings-body"><EpisodeSettings scope="environment" hasQuickEnvironment config={test.environment} onChange={updateEnvironment} profiles={profiles} episodeSchema={episodeSchema}/><p className="field-hint">Repeats choose new random starting numbers for each run. Switching environment type resets teams to that environment’s defaults.</p></div></details>
  </div>;
  if(stage==='teams')return <div className="test-stage teams-stage"><div className="team-editors">{test.organizations.map((org,index)=><section className="team-editor" key={org.id} aria-label={'Team '+(index+1)}>
    <div className="team-editor-heading"><span>Team {index+1}</span><button className="icon-button danger-text" aria-label={'Remove '+org.name} disabled={test.organizations.length<=2} title={test.organizations.length<=2?'A comparison needs at least two teams':'Remove this team'} onClick={()=>onChange({...test,organizations:test.organizations.filter(o=>o.id!==org.id)})}><Trash2 size={16} aria-hidden="true"/></button></div>
    <TeamDiagram architecture={org.team.architecture} workers={org.team.workers}/>
    <label className="field">Team label<input maxLength={100} value={org.name} onChange={e=>updateOrg(org.id,{name:e.target.value})}/></label>
    <SimpleSetup scope="organization" config={organizationConfig(test,org)} onChange={config=>updateOrganization(org.id,config)}/>
    <p className="team-model-note">{org.cognition.provider==='scripted'?'Programmed rules. No AI requests.':org.cognition.provider==='ollama'?'Uses your installed local AI model.':'Uses OpenAI. API requests may cost money.'}</p>
    <details><summary>More team settings</summary><EpisodeSettings scope="organization" config={organizationConfig(test,org)} onChange={config=>updateOrganization(org.id,config)} episodeSchema={episodeSchema}/></details>
  </section>)}</div><button className="add-team-button" disabled={test.organizations.length>=16} onClick={()=>onChange({...test,organizations:[...test.organizations,organization(test.environment,'independent')]})}><Plus size={18} aria-hidden="true"/> Add another team</button><p className="field-hint">For a comparison of structure alone, use the same team size, model, and other settings.</p></div>;
  return <div className="test-stage repeats-stage"><label className="field large-number-field">Runs per team<input type="number" min={1} max={1000} value={test.repetitions} onChange={e=>onChange({...test,repetitions:Number(e.target.value)})}/></label><div className="repeat-presets" role="group" aria-label="Choose runs per team">{[5,20,50,100].map(n=><button className={test.repetitions===n?'secondary selected':'secondary'} key={n} aria-pressed={test.repetitions===n} onClick={()=>onChange({...test,repetitions:n})}>{n} runs</button>)}</div>
    <div className="repeat-equation"><div><strong>{test.organizations.length}</strong><span>teams</span></div><span aria-hidden="true">×</span><div><strong>{test.repetitions}</strong><span>runs each</span></div><span aria-hidden="true">=</span><div><strong>{test.organizations.length*test.repetitions}</strong><span>runs in this test</span></div></div>
    <div className="repeat-explanation"><h3>Different repeats. Matching starting conditions.</h3><p>Each repeat gets a different random starting number. Every team in that repeat gets the same number for the environment, event timing, and message scheduling.</p><p>Different actions can lead to different outcomes even with the same starting number. AI responses may also vary.</p></div>
    <label className="field">Random seed <span className="label-hint">A starting number used to recreate the same list of random conditions.</span><input type="number" min={0} max={4294967295} value={test.random_seed} onChange={e=>onChange({...test,random_seed:Number(e.target.value)})}/></label>
    <p className="field-hint">You can keep {test.random_seed}. Change it when you want a different set of starting conditions. Current challenge: {displayName(test.environment.scenario.research?.recipe??test.environment.scenario.profile)}.</p>
  </div>;
}
