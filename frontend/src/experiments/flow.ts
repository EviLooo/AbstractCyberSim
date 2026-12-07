import type {Plan,PlannedTest} from './types.ts';
export const stages = [
  {id:'environment',label:'Environment',title:'Set the challenge',description:'Choose what every team will face in this test.'},
  {id:'teams',label:'Teams',title:'Choose the teams to compare',description:'Each team uses this test’s environment. Set how they coordinate and make decisions.'},
  {id:'repeats',label:'Repeats',title:'Repeat under different conditions',description:'Choose how many runs each team gets. Teams share the same random starting numbers for each repeat.'},
  {id:'review',label:'Review & run',title:'Review your experiment',description:'Check the full plan before starting. Every test runs all of its selected teams.'},
] as const;
export type Stage = typeof stages[number]['id'];
export function episodeCount(plan:Plan) {return plan.tests.reduce((sum,t)=>sum+t.repetitions*t.organizations.length,0);}
export function selectedTestPlan(plan:Plan,testId:string):Plan {
  const test=plan.tests.find(t=>t.id===testId);
  if(!test)throw new Error('Select a test before running.');
  return {...plan,name:test.name,tests:[test]};
}
export function comparisonDifferences(test:PlannedTest) {
  const differences:string[]=[];
  if(new Set(test.organizations.map(o=>o.team.workers)).size>1)differences.push('team size');
  if(new Set(test.organizations.map(o=>JSON.stringify(o.cognition))).size>1)differences.push('decision settings');
  if(new Set(test.organizations.map(o=>{const {seed,...settings}=o.communication;return JSON.stringify(settings);})).size>1)differences.push('message settings');
  if(new Set(test.organizations.map(o=>o.schedule_mode)).size>1)differences.push('action capacity');
  if(new Set(test.organizations.map(o=>o.team.claim_ttl)).size>1)differences.push('task reservation time');
  return differences;
}
