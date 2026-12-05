import {Plus,Trash2} from 'lucide-react';
import SimpleSetup from '../SimpleSetup';
import EpisodeSettings from '../EpisodeSettings';
import type {EpisodeSchema,SettingsProfile} from '../EpisodeSettings';
import type {EpisodeConfig} from '../types';
import {organization,organizationConfig} from './types';
import type {Organization,PlannedTest} from './types';

export default function TestEditor({test,onChange,profiles,episodeSchema}:{test:PlannedTest;onChange:(t:PlannedTest)=>void;profiles:SettingsProfile[];episodeSchema?:EpisodeSchema}) {
  function updateEnvironment(environment:EpisodeConfig) {
    const changedProfile=environment.scenario.profile!==test.environment.scenario.profile;
    onChange({...test,environment,organizations:changedProfile?test.organizations.map(o=>({...o,
      team:{...environment.team,architecture:o.team.architecture},communication:structuredClone(environment.communication),
      cognition:structuredClone(environment.cognition),schedule_mode:environment.schedule.mode})):test.organizations});
  }
  function updateOrganization(id:string,config:EpisodeConfig) {
    onChange({...test,organizations:test.organizations.map(o=>o.id===id?{...o,team:config.team,communication:config.communication,cognition:config.cognition,schedule_mode:config.schedule.mode}:o)});
  }
  function updateOrg(id:string,patch:Partial<Organization>) {onChange({...test,organizations:test.organizations.map(o=>o.id===id?{...o,...patch}:o)});}
  return <div className="experiment-test-editor">
    <label className="field">Test name<input maxLength={100} value={test.name} onChange={e=>onChange({...test,name:e.target.value})}/></label>
    <div className="experiment-editor-grid"><section><div className="section-label">01 / SHARED ENVIRONMENT</div>
      <SimpleSetup scope="environment" config={test.environment} onChange={updateEnvironment}/>
      <details className="advanced-settings"><summary>All environment settings</summary><div className="advanced-settings-body"><EpisodeSettings scope="environment" config={test.environment} onChange={updateEnvironment} profiles={profiles} episodeSchema={episodeSchema}/><p className="field-hint">Trial randomization replaces world, recipe, event, scheduling, and communication seeds. Changing the scenario profile resets organization defaults to that profile.</p></div></details>
      <div className="section-label">02 / REPEATED TRIALS</div>
      <label className="field">Trials per organization<input type="number" min={1} max={1000} value={test.repetitions} onChange={e=>onChange({...test,repetitions:Number(e.target.value)})}/></label>
      <label className="field">Random seed for this test<input type="number" min={0} max={4294967295} value={test.random_seed} onChange={e=>onChange({...test,random_seed:Number(e.target.value)})}/></label>
      <p className="field-hint">Every trial gets a different random seed. Organizations share matching world, scenario, scheduling, and communication seeds. Keeping this test seed reproduces the seed list.</p>
    </section><section><div className="heading-row"><div className="section-label">03 / ORGANIZATIONS TO COMPARE</div><button className="text-button" disabled={test.organizations.length>=16} onClick={()=>onChange({...test,organizations:[...test.organizations,organization(test.environment,'independent')]})}><Plus size={15} aria-hidden="true"/> Add organization</button></div>
      <p className="field-hint">Choose each structure and its settings. These override the shared environment’s team defaults.</p>
      {test.organizations.map((org,index)=><details className="experiment-organization" key={org.id} open={index===0}><summary>{org.name} · {org.team.workers} agents · {org.team.architecture}</summary><div className="advanced-settings-body"><label className="field">Organization label<input maxLength={100} value={org.name} onChange={e=>updateOrg(org.id,{name:e.target.value})}/></label>
        <SimpleSetup scope="organization" config={organizationConfig(test,org)} onChange={config=>updateOrganization(org.id,config)}/>
        <details><summary>Advanced organization settings</summary><EpisodeSettings scope="organization" config={organizationConfig(test,org)} onChange={config=>updateOrganization(org.id,config)} episodeSchema={episodeSchema}/></details>
        <button className="text-button" disabled={test.organizations.length<=2} onClick={()=>onChange({...test,organizations:test.organizations.filter(o=>o.id!==org.id)})}><Trash2 size={14} aria-hidden="true"/> Remove organization</button>
      </div></details>)}
    </section></div>
  </div>;
}
