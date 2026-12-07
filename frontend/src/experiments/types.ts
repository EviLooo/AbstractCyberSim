import type {EpisodeConfig} from '../types';

export type Organization = {
  id:string; name:string; team:EpisodeConfig['team']; communication:EpisodeConfig['communication'];
  cognition:EpisodeConfig['cognition']; schedule_mode:EpisodeConfig['schedule']['mode'];
};
export type PlannedTest = {id:string;name:string;environment:EpisodeConfig;organizations:Organization[];repetitions:number;random_seed:number};
export type Plan = {schema_version:'planner_v1';name:string;tests:PlannedTest[];parallelism:number};
export type Attempt = {metrics?:{cost_usd?:number|null;cost_usd_known?:number;execution_seconds?:number};id:string;run_id:string;status:string;error?:string;reason?:string};
export type Queue = {active_test_ids?:string[];id:string;name:string;status:string;error?:string;planner_spec:Plan;jobs:{test_id:string;job_id:string;test_name:string;organization_name:string;replicate:number;status:string;attempts:Attempt[]}[]};
export type Benchmark = {id:string;label:string;unit:string;direction:string;description:string};
export type Results = {cost_usd_known_total?:number|null;cost_usd_total?:number|null;benchmarks:Benchmark[];note:string;groups:{cost_usd_known_total?:number|null;cost_usd_total?:number|null;cost_attempts_recorded?:number;cost_attempts_total?:number;hierarchy_mode?:string|null;test_id:string;test_name:string;organization_id:string;organization_name:string;planned:number;completed:number;failed:number;excluded:number;censored:number;values:Record<string,number|null>;samples:Record<string,number>}[]};

export function organization(config:EpisodeConfig,architecture:EpisodeConfig['team']['architecture']):Organization {
  return {id:crypto.randomUUID(),name:{hierarchy:'Centralized hierarchy',swarm:'Decentralized swarm',independent:'Independent agents'}[architecture],
    team:{...structuredClone(config.team),architecture},communication:structuredClone(config.communication),
    cognition:structuredClone(config.cognition),schedule_mode:config.schedule.mode};
}
export function newTest(config:EpisodeConfig,index:number):PlannedTest {
  const environment=structuredClone(config);
  environment.purpose='evaluation';
  environment.team.workers=environment.scenario.research?2:environment.team.workers;
  return {id:crypto.randomUUID(),name:`Test ${index}`,environment,
    organizations:[organization(environment,'hierarchy'),organization(environment,'swarm')],repetitions:50,random_seed:101};
}
export function organizationConfig(test:PlannedTest,org:Organization):EpisodeConfig {
  return {...test.environment,team:org.team,communication:org.communication,cognition:org.cognition,
    schedule:{...test.environment.schedule,mode:org.schedule_mode}};
}
