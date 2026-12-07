import test from 'node:test';
import assert from 'node:assert/strict';
import {comparisonDifferences,episodeCount,selectedTestPlan} from '../src/experiments/flow.ts';
import {requestError,displayName,agentName} from '../src/language.ts';

const team=(architecture)=>({id:architecture,team:{architecture,workers:2,claim_ttl:5},cognition:{provider:'scripted',scripted_policy:'evidence_controller'},communication:{seed:1,extra_delay:0},schedule_mode:'per_worker'});
test('review does not confuse a change in structure with another changed condition',()=>{
  const t={repetitions:5,organizations:[team('hierarchy'),team('swarm')]};
  assert.deepEqual(comparisonDifferences(t),[]);
  assert.equal(episodeCount({tests:[t,{...t,repetitions:3}]}),16);
  t.organizations[1].communication.seed=99;
  assert.deepEqual(comparisonDifferences(t),[],'planner replaces message seeds when it pairs trials');
  t.organizations[1].team.workers=4;
  t.organizations[1].communication.extra_delay=2;
  assert.deepEqual(comparisonDifferences(t),['team size','message settings']);
});
test('review flags model and action-capacity differences as additional variables',()=>{
  const t={organizations:[team('hierarchy'),team('swarm')]};
  t.organizations[1].cognition.provider='ollama';
  t.organizations[1].schedule_mode='team_cap_one';
  assert.deepEqual(comparisonDifferences(t),['decision settings','action capacity']);
});
test('validation errors explain the field without dumping configuration data',()=>{
  const text=requestError([{loc:['body','tests',0,'organizations',1,'team','workers'],msg:'Value error, Choose 1, 2 or 4',input:{secret:'hidden'}}]);
  assert.equal(text,'Tests / item 1 / Organizations / item 2 / Team / Workers: Choose 1, 2 or 4');
  assert.ok(!text.includes('hidden'));
  assert.equal(displayName('unverified_world'),'Environment failed the setup check');
  assert.equal(agentName('Red_0'),'Agent 1');
});

test('selected test controls never expand the rest of the workspace',()=>{
  const plan={name:'Workspace',parallelism:2,tests:[
    {id:'A',name:'Selected',repetitions:1,organizations:[team('hierarchy'),team('swarm')]},
    {id:'B',name:'Unrelated',repetitions:4,organizations:[team('hierarchy'),team('swarm')]}]};
  const scoped=selectedTestPlan(plan,'A');
  assert.equal(episodeCount(plan),10);
  assert.equal(episodeCount(scoped),2);
  assert.deepEqual(scoped.tests.map(t=>t.id),['A']);
  assert.equal(scoped.name,'Selected');
  assert.equal(plan.tests.length,2);
  assert.throws(()=>selectedTestPlan(plan,'missing'));
});
