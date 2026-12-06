import test from 'node:test';
import assert from 'node:assert/strict';
import {projectOverview} from '../src/overviewProjection.ts';

function frame(){return {
  tick:15,status:'completed',private_views:{Red_0:{mission:{target_names:['goal']},native:{sessions:[]},inbox:[]},Red_1:{mission:{target_names:['goal']},native:{sessions:[]},inbox:[]}},
  actions:[{actor:'Red_0',valid:true,proposal:{action:'Probe'},outcome:'FALSE'},{actor:'Red_1',valid:true,proposal:{action:'PrivilegeEscalate'},outcome:'TRUE'}],
  score:{targets_reached:1,target_count:1,controlled_hosts:['secret'],mission_success:true,mission:{success:true,hold_ticks:1,required_hold_ticks:1}},
  cognition:{is_llm:false,charged_tokens:0},messages:[],
};}

test('plain overview translates recorded actions and confirms actual mission success',()=>{
  const data=projectOverview(frame(),'truth');
  assert.equal(data.headline,'Mission complete');assert.equal(data.targets,1);
  assert.equal(data.agents[0].activity,'Testing a possible approach');assert.equal(data.agents[0].result,'Did not succeed');
  assert.equal(data.agents[1].activity,'Trying to gain administrator access');
});
test('private overview cannot reveal team success, peer actions or hidden target access',()=>{
  const data=projectOverview(frame(),'Red_0');
  assert.equal(data.success,false);assert.equal(data.targets,0);assert.equal(data.targetCount,1);
  assert.equal(data.headline,'This agent’s view');assert.deepEqual(data.agents.map(a=>a.id),['Red_0']);
  assert.equal(JSON.stringify(data).includes('secret'),false);assert.equal(data.hold,null);
});
test('finished, rejected and pending actions are not described as successful',()=>{
  const f=frame();f.score.mission_success=false;f.score.mission.success=false;
  f.actions[0].valid=false;f.actions[1].outcome='IN_PROGRESS';
  const data=projectOverview(f,'truth');
  assert.equal(data.headline,'Run finished');assert.equal(data.success,false);
  assert.equal(data.agents[0].result,'Could not execute');assert.equal(data.agents[1].result,'Unfinished when this run ended');
});
