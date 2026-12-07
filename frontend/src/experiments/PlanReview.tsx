import {hierarchyLabel} from '../HierarchySettings';
import {CheckCircle2,Info} from 'lucide-react';
import {displayName} from '../language';
import {comparisonDifferences,episodeCount} from './flow';
import type {Plan} from './types';

export default function PlanReview({plan,onEdit}:{plan:Plan;onEdit:(id:string)=>void}) {
  return <div className="plan-review"><div className="review-intro"><CheckCircle2 size={22} aria-hidden="true"/><div><strong>{episodeCount(plan)} runs across {plan.tests.length} {plan.tests.length===1?'test':'tests'}</strong><p>Review the settings below, then start from the run panel.</p></div></div>{plan.tests.map(test=>{
    const differences=comparisonDifferences(test);
    return <section key={test.id} className="review-test"><header><h3>{test.name}</h3><button className="text-button" onClick={()=>onEdit(test.id)}>Edit test</button></header><p>{displayName(test.environment.scenario.research?.recipe??test.environment.scenario.profile)} · up to {test.environment.schedule.max_ticks} steps per run</p><div className="review-team-list">{test.organizations.map(team=><div key={team.id}><span><strong>{team.name}</strong><small>{team.team.architecture==='hierarchy'?hierarchyLabel(team.team.hierarchy_mode):displayName(team.team.architecture)} · {team.team.workers} agents · {team.cognition.provider==='scripted'?'programmed rules':team.cognition.model||'choose a model'}</small></span><span>{test.repetitions} runs</span></div>)}</div>
    {!!differences.length&&<div className="comparison-caution"><Info size={17} aria-hidden="true"/><p>These teams also differ in {differences.join(', ')}. Those settings may affect the result alongside team structure.</p></div>}
    </section>;
  })}<div className="plain-notice"><strong>What you’ll get</strong><p>Mission success, steps to success, AI token usage, and differences in recorded actions. More detailed measurements and each run’s history are available too.</p></div></div>;
}
