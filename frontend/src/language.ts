import type {Run} from './types';

/** Display names only. Saved identifiers and simulation logic stay unchanged. */
const names:Record<string,string> = {
  ready:'Ready',initializing:'Preparing',running:'Running',paused:'Paused',pending:'Waiting',
  completed:'Finished',errored:'Stopped with an error',interrupted:'Interrupted',excluded:'Setup check failed',
  stopped:'Stopped',hierarchy:'Coordinator-led team',swarm:'Peer-led team',independent:'Independent agents',
  exploration:'Explore by hand',evaluation:'Fixed evaluation',
  TRUE:'Succeeded',FALSE:'Failed',IN_PROGRESS:'Still working',UNKNOWN:'Not confirmed',
  Sleep:'Wait',Probe:'Test a connection or service',InspectArtifacts:'Look for clues',AttemptAccess:'Try to gain access',
  DiscoverRemoteSystems:'Discover computers',DiscoverNetworkServices:'Scan services',
  ExploitRemoteService:'Try to gain access',PrivilegeEscalate:'Try to gain administrator access',EstablishPivot:'Start working from this computer',
  tick_limit:'Step limit reached',mission_success:'Mission achieved',token_budget:'AI token budget reached',
  user_stop:'Stopped by you',service_restart:'Service restarted',unverified_world:'Environment failed the setup check',
  per_worker:'One action per agent',team_cap_one:'One action for the whole team',
  delivered:'Delivered',dropped_loss:'Lost in transit',dropped_link:'Connection unavailable',
  dropped_capacity:'Message capacity exceeded',expired:'Expired before delivery',
  evidence_controller:'Choose using available clues',observed_planner:'Plan using known requirements',
  fixed_workflow:'Follow a fixed sequence',linear_control:'Simple reference task',investigate:'Investigate',
  combine:'Combine capabilities',recover:'Adapt to changes',passive:'No active response',monitor:'Monitor activity',
  reactive_restore:'Monitor and restore computers',none:'None',patch_rfi:'Disable external imports',restore:'Restore the computer',
  seeded:'Choose using the random seed',import_enabled:'External imports allowed',import_disabled:'External imports blocked',
  source_denied:'Source computer blocked',ssh_hardened:'Stronger SSH sign-in',valid:'Valid',wrong_scope:'Wrong permissions',invalid:'Invalid',
};
export function displayName(value:string) {return names[value]??value.replaceAll('_',' ').replace(/^./,c=>c.toUpperCase());}
export function agentName(value:string) {return /^Red_\d+$/.test(value)?`Agent ${Number(value.slice(4))+1}`:value==='Coordinator'?'Coordinator':value;}

export function requestError(detail:unknown):string {
  if(typeof detail==='string')return detail;
  if(Array.isArray(detail))return detail.map(issue=>{
    const parts=(issue.loc??[]).filter((part:unknown)=>part!=='body').map((part:unknown)=>typeof part==='number'?`item ${part+1}`:displayName(String(part)));
    return `${parts.join(' / ')}: ${String(issue.msg??'Check this value').replace(/^Value error, /,'')}`;
  }).join('\n');
  return 'The request could not be completed. Check the service connection and try again.';
}

// One display status for run lists and the Laboratory. Stop reasons are not
// used for execution eligibility; only a recorded simulator error wins here.
export function runStatus(run:Pick<Run,'status'|'termination_reason'|'error'>):string{
  if(run.status==='errored'||(run.status==='completed'&&run.error&&run.termination_reason!=='token_budget'))return 'errored';
  if(['completed','stopped','interrupted'].includes(run.status)&&run.termination_reason==='token_budget')return 'token_budget';
  return run.status;
}
export const stepCount=(n:number)=>n+' '+(n===1?'step':'steps');
