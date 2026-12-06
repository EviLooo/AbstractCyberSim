import type {Frame} from './types';
import {projectSummary} from './projection.ts';
import {agentName} from './language.ts';

const actionNames:Record<string,string>={
  Sleep:'Waiting',DiscoverRemoteSystems:'Looking for computers',DiscoverNetworkServices:'Checking available services',
  Probe:'Testing a possible approach',InspectArtifacts:'Looking for clues and keys',AttemptAccess:'Trying to gain access',
  ExploitRemoteService:'Trying to gain access',PrivilegeEscalate:'Trying to gain administrator access',EstablishPivot:'Preparing access from this computer',
};

export function projectOverview(frame:Frame,view:string) {
  const summary=projectSummary(frame,view);
  // A private view must not derive team success, defender intent or peer activity from truth.
  const mission=view==='truth'?frame.score.mission:null;
  const success=view==='truth' && (mission?.success ?? frame.score.mission_success);
  const failed=!!mission?.failure;
  const headline=view!=='truth'?'This agent’s view':success?'Mission complete':failed?'Mission not completed':frame.status==='errored'?'Run stopped with an error':
    ['completed','stopped','interrupted'].includes(frame.status)?'Run finished':frame.tick===0?'Ready to begin':'Mission in progress';
  const detail=view!=='truth'?'Only this agent’s observations and access are shown. Team success is not confirmed here.':
    success?'The required target access was confirmed.':failed?'A mission requirement was not met.':
    ['completed','stopped','interrupted','errored'].includes(frame.status)?'The run ended without a confirmed mission success.':
    frame.tick===0?'Press Step to see one decision, or Run to continue.':'Follow the agents below, or select a computer on the map.';
  const actors=view==='truth'?Object.keys(frame.private_views):frame.private_views[view]?[view]:[];
  const agents=actors.map(id=>{
    const action=frame.actions.find(a=>a.actor===id);
    let result='No action yet';
    if(action)result=!action.valid?'Could not execute':action.proposal.action==='Sleep'?'No new action':
      action.outcome==='IN_PROGRESS'?(['completed','stopped','interrupted','errored'].includes(frame.status)?'Unfinished when this run ended':'Still working'):action.outcome==='TRUE'?'Succeeded':action.outcome==='FALSE'?'Did not succeed':'Result not confirmed';
    return {id,name:agentName(id),activity:action?(actionNames[action.proposal.action]??'Performing an action'):'Ready',result};
  });
  return {headline,detail,success,targets:summary.targets,targetCount:summary.targetCount,agents,
    hold:mission && !success && mission.hold_ticks>0?`Keeping access: ${mission.hold_ticks} of ${mission.required_hold_ticks} steps`:null};
}
