"""Versioned benchmark registry. Add or change metrics here, independently of the UI."""
from collections import Counter
from statistics import mean

from backend.app.storage import digest


BENCHMARKS = {
    'success': ('Mission success rate', 'fraction', 'higher', 'The share of finished runs that achieved the mission. For example, 8 successes out of 10 runs is 80%. Runs where the agents tried but failed still count.'),
    'success_tick': ('Steps to success', 'steps', 'lower', 'Average simulation steps needed to first achieve the mission, counting successful runs only. Failed missions are listed separately; they are not treated as fast completions. A step is simulation time, not seconds.'),
    'charged_tokens': ('AI tokens per run', 'tokens', 'lower', 'Average recorded AI token usage per finished run, including failed missions. Tokens are chunks of text sent to and returned by the model. Runs with unknown usage are left out of this average. Programmed rules use no AI tokens.'),
    'execution_seconds': ('Execution time per run', 'seconds', 'lower', 'Average measured active tick execution time in seconds. Includes model waits and failed steps; excludes pauses, setup, checkpoint writes and pacing between ticks. Older runs have no measurement.'),
    'behavioral_variance': ('Behavior differences', 'variance', 'neutral', 'How much the teams’ recorded actions differ between repeated runs. Zero means the recorded choices match at every step; a higher number means more differences. If a run ends early, its remaining steps count as finished. At least two runs are needed. Different environments also affect this score, so it does not measure AI inconsistency alone. More variation is not automatically better or worse.'),
}

# These descriptions refer to the actual counters in evaluation.py,
# research_metrics.py, diagnostics.py, and providers.py. Raw keys stay stable.
METRIC_HELP = {
    'delegated_objectives_completion_claimed': 'Distinct delegated objective revisions reported completed by a worker, awaiting coordinator review; not verified native success.',
    'delegated_objectives_cancelled': 'Distinct delegated objective revisions whose cancellation was delivered to the worker.',
    'coordinator_protocol_errors': 'Objective coordinator decisions still invalid after the bounded correction; existing goals retained and no new assignments fabricated.',
    'worker_objective_protocol_errors': 'Distinct objectives blocked because worker output stayed invalid after the bounded correction; not successful completion.',
    'coordinator_reviews': 'Planning reviews in objective hierarchy, including scripted reviews; distinct from billed API calls.',
    'delegated_objectives_issued': 'New bounded worker objectives issued by the coordinator, including replacements and tasks still in transit.',
    'delegated_objectives_completed': 'Distinct delegated objectives whose completion was observed by the owning worker; not mission completion.',
    'delegated_objectives_blocked': 'Distinct delegated objectives the owning worker reported blocked.',
    'delegated_objectives_expired': 'Distinct delegated objectives that expired locally before completion.',
    'delegated_objectives_exhausted': 'Distinct delegated objectives that used their local non-wait action allowance.',
    'organization_rejections': 'Worker proposals blocked by the organization gate before native execution.',
    'private_evidence_rejections': 'Worker proposals blocked because required evidence was unavailable locally.',
    'gate_rejections': 'Organization and private-evidence gate rejections combined.',
    'decision_attempts': 'Non-wait proposals submitted or blocked by a pre-submission gate.',
    'rejected_decisions_total': 'All rejected non-wait decisions, including native checks and pre-submission gates, counted once.',

    'attempted_actions': 'New non-wait actions submitted by agents, including rejected actions.',
    'invalid_actions': 'Submitted non-wait actions rejected by the action checks.',
    'invalid_rate': 'The share of submitted non-wait actions rejected by the action checks.',
    'duplicate_actions': 'Extra non-wait actions with the same action name and target submitted at the same step.',
    'message_delivered': 'Message copies that reached their recipients.',
    'message_dropped': 'Message copies dropped or expired before delivery.',
    'message_pending': 'Message copies still waiting for delivery when the run ended.',
    'calls': 'AI model requests, including requests that failed or needed a format repair.',
    'unknown_usage_calls': 'AI requests whose actual token usage was not returned. Their budget uses an estimate.',
    'provider_failures': 'AI requests that ended with a request or response-processing error.',
    'provider_refusals': 'AI requests where the provider explicitly refused to answer.',
    'is_llm': 'Whether the run used an AI model. One means AI; zero means programmed rules.',
    'time_to_success_censored': 'Whether the mission was still unsuccessful when the run ended.',
    'native_ticks_observed': 'Simulation steps recorded before the run ended.',
    'declared_horizon': 'The configured maximum number of simulation steps.',
    'restricted_completion_ticks': 'Steps to first success, or the configured step limit if the mission never succeeded. This keeps failed missions in the timing comparison.',
    'completion_censored': 'Whether success had not been observed before the run ended.',
    'admitted_access_attempts': 'New access attempts accepted for execution, including attempts still in progress when the run ended.',
    'completed_access_attempts': 'Access attempts that finished with a success or failure result.',
    'partial_access_attempts': 'Accepted access attempts that had not finished when the run ended.',
    'failed_access_attempts': 'Finished access attempts that returned failure.',
    'completed_probes': 'Finished tests of a connection, service, or sign-in condition.',
    'completed_inspections': 'Finished searches for notes and credentials on accessible computers.',
    'unchanged_repeated_access_attempts': 'Repeated attempts with the same method and source, without a changed knowledge state or new cited evidence.',
    'comparable_duplicate_admissions': 'Extra accepted actions with matching action parameters at the same step.',
    'worker_wait_ticks': 'Agent waiting steps, including deliberate waiting.',
    'recipient_copy_bytes_created': 'Bytes of message copies created for recipients. A message sent to two recipients counts twice.',
    'recipient_copy_bytes_delivered': 'Bytes of message copies that reached recipients.',
    'assignment_copies': 'Copies of task assignments sent to agents.',
    'claim_copies': 'Copies of messages where an agent announces the task it plans to do.',
    'report_copies': 'Copies of reports sent by agents.',
    'evidence_uses': 'Recorded uses of cited test or artifact evidence when actions were accepted.',
    'peer_evidence_uses': 'Uses of cited evidence that originally came from another agent.',
    'stale_evidence_uses': 'Uses of cited evidence that had passed the configured age limit. Old evidence is not necessarily incorrect.',
    'conflicting_evidence_records': 'Distinct evidence records marked as disagreeing with another record.',
    'contradicting_refresh_records': 'New evidence records that contradicted an earlier observation.',
    'access_method_changes': 'Changes in access method between an agent’s accepted attempts on the same target.',
    'access_source_changes': 'Changes in source computer between an agent’s accepted attempts on the same target.',
    'mean_evidence_age_at_admission': 'Average age in simulation steps of cited evidence when an action was accepted.',
    'observed_access_losses': 'Access-loss events noticed by agents from their own connection status.',
    'no_observable_access_loss': 'Whether agents recorded no access loss. This does not establish that recovery was fast.',
    'mission_hold_ticks': 'Consecutive steps with all final mission access requirements met at the end of the run.',
    'mission_best_hold_ticks': 'Longest consecutive period with all final mission access requirements met.',
    'mission_resets': 'Times the final access-holding counter was reset.',
    'objective_resets': 'Total resets of individual mission-objective counters.',
    'mission_deadline_tick': 'The last simulation step allowed by the mission deadline.',
    'multiple_candidate_decisions': 'Decisions where the recorded programmed policy had multiple available choices.',
    'changed_state_decisions': 'Recorded programmed-policy decisions with a changed observed state.',
    'completed_failed_actions': 'Completed non-wait actions with a recorded failure result.',
    'source_switches': 'Changes in the connection an agent uses for new non-wait actions.',
}

METRIC_LABELS = {
    'organization_rejections':'Organization gate rejections',
    'private_evidence_rejections':'Private evidence gate rejections',
    'gate_rejections':'Pre-submission rejections',
    'decision_attempts':'Decision attempts',
    'rejected_decisions_total':'All rejected decisions',

    'attempted_actions':'Actions submitted', 'invalid_actions':'Actions rejected', 'invalid_rate':'Share of actions rejected',
    'duplicate_actions':'Repeated actions on the same target', 'message_delivered':'Messages delivered',
    'message_dropped':'Messages lost or expired', 'message_pending':'Messages still waiting',
    'calls':'AI requests', 'unknown_usage_calls':'Requests with unknown token usage',
    'provider_failures':'AI request errors', 'provider_refusals':'AI refusals', 'is_llm':'Runs using an AI model',
    'time_to_success_censored':'Runs without mission success', 'native_ticks_observed':'Recorded simulation steps',
    'declared_horizon':'Configured step limit', 'restricted_completion_ticks':'Completion steps including the limit for failed missions',
    'completion_censored':'Runs ending before success', 'admitted_access_attempts':'Access attempts started',
    'completed_access_attempts':'Access attempts finished', 'partial_access_attempts':'Access attempts unfinished',
    'failed_access_attempts':'Access attempts that failed', 'completed_probes':'Connection and service tests finished',
    'completed_inspections':'Clue searches finished', 'unchanged_repeated_access_attempts':'Repeated access attempts without new information',
    'comparable_duplicate_admissions':'Matching actions started at the same step', 'worker_wait_ticks':'Agent waiting steps',
    'recipient_copy_bytes_created':'Message bytes created for recipients', 'recipient_copy_bytes_delivered':'Message bytes delivered',
    'assignment_copies':'Task-assignment message copies', 'claim_copies':'Task-reservation message copies',
    'report_copies':'Agent-report message copies', 'evidence_uses':'Clues cited in accepted actions',
    'peer_evidence_uses':'Clues from other agents used', 'stale_evidence_uses':'Old clues used',
    'conflicting_evidence_records':'Disagreeing clue records', 'contradicting_refresh_records':'New clues contradicting earlier ones',
    'access_method_changes':'Changes in access method', 'access_source_changes':'Changes in source computer',
    'mean_evidence_age_at_admission':'Clue age when an action starts', 'observed_access_losses':'Access losses noticed by agents',
    'no_observable_access_loss':'Runs with no access loss noticed', 'mission_hold_ticks':'Final consecutive steps holding target access',
    'mission_best_hold_ticks':'Longest period holding target access', 'mission_resets':'Target-access counter restarts',
    'objective_resets':'Mission-stage counter restarts', 'mission_deadline_tick':'Mission deadline step',
    'multiple_candidate_decisions':'Programmed decisions with multiple choices',
    'changed_state_decisions':'Programmed decisions after a changed observation',
    'completed_failed_actions':'Actions ending in failure', 'source_switches':'Changes in agent connection',
}


def action_sequence(frames):
    """Keep actor, timing, target and action parameters, without rationales or hidden truth."""
    keys = ('action', 'target', 'source_host', 'method', 'probe', 'port', 'token_ref')
    return [digest(sorted([(a['actor'], [a['proposal'].get(k) for k in keys])
                           for a in f.get('actions', []) if a.get('submitted', True)], key=lambda a: a[0]))
            for f in frames[1:]]


def sequence_variance(sequences):
    n = len(sequences)
    if n < 2:
        return None
    length = max(map(len, sequences), default=0)
    if not length:
        return 0.0
    total = 0.0
    for i in range(length):
        counts = Counter(s[i] if i < len(s) else 'END' for s in sequences)
        total += (1 - sum((c/n)**2 for c in counts.values())) * n/(n-1)
    return total/length


def summarize_batch(state):
    groups = {}
    costs = {}
    for job in state['jobs']:
        key = (job.get('test_id', 'legacy'), job.get('organization_id', job['config']['team']['architecture']))
        group = groups.setdefault(key, {'test_id': key[0], 'test_name': job.get('test_name', state['name']),
            'organization_id': key[1], 'organization_name': job.get('organization_name', key[1]),
            'hierarchy_mode': job['config']['team'].get('hierarchy_mode','action_v1') if job['config']['team']['architecture']=='hierarchy' else None,
            'planned': 0, 'completed': 0, 'failed': 0, 'excluded': 0, 'rows': []})
        bucket = costs.setdefault(key, [])
        for attempt in job['attempts']:
            receipt = attempt.get('metrics', {})
            bucket.append((receipt.get('cost_usd'), receipt.get('cost_usd_known', receipt.get('cost_usd'))))
        group['planned'] += 1
        if job['status'] == 'excluded':
            group['excluded'] += 1
        if not job['attempts']:
            continue
        attempt = job['attempts'][-1]
        if attempt['status'] == 'errored' and job['status'] != 'excluded':
            group['failed'] += 1
        if job['status'] == 'completed' and attempt['status'] == 'completed':
            group['completed'] += 1
            group['rows'].append(attempt.get('metrics', {}))
    # Existing scalar engine benchmarks become columns automatically.
    numeric = {k for g in groups.values() for r in g['rows'] for k, v in r.items()
               if isinstance(v, (int, float)) and not k.endswith('version')}
    definitions = dict(BENCHMARKS)
    for key in sorted(numeric - definitions.keys()):
        explanation = METRIC_HELP.get(key, key.replace('_', ' ').capitalize() + ' as recorded by the simulator.')
        unit = 'fraction' if key in {'is_llm','time_to_success_censored','completion_censored','no_observable_access_loss','invalid_rate'} else 'value'
        definitions[key] = (METRIC_LABELS.get(key, key.replace('_', ' ').capitalize()), unit, 'neutral', 'Average per finished run: ' + explanation)
    output = []
    for group in groups.values():
        rows = group.pop('rows')
        values, samples = {}, {}
        for key in definitions:
            if key == 'behavioral_variance':
                sequences = [r['action_sequence'] for r in rows if 'action_sequence' in r]
                values[key], samples[key] = sequence_variance(sequences), len(sequences)
            else:
                recorded = [r[key] for r in rows if isinstance(r.get(key), (int, float))
                            and not (key == 'charged_tokens' and r.get('unknown_usage_calls', 0))]
                values[key], samples[key] = mean(recorded) if recorded else None, len(recorded)
        receipts = costs[(group['test_id'], group['organization_id'])]
        group['cost_usd_total'] = sum(v[0] for v in receipts) if receipts and all(v[0] is not None for v in receipts) else None
        known = [v[1] for v in receipts if v[1] is not None]
        group['cost_usd_known_total'] = sum(known) if known else None
        group['cost_attempts_recorded'] = sum(v[0] is not None for v in receipts)
        group['cost_attempts_total'] = len(receipts)
        group.update(values=values, samples=samples, censored=sum(not r.get('success') for r in rows))
        output.append(group)
    totals = [g['cost_usd_total'] for g in output]
    known_totals = [g['cost_usd_known_total'] for g in output if g['cost_usd_known_total'] is not None]
    return {'cost_usd_known_total':sum(known_totals) if known_totals else None, 'cost_usd_total': sum(totals) if totals and all(v is not None for v in totals) else None, 'formula_version': 'planner_benchmarks_v1', 'groups': output,
            'benchmarks': [{'id': k, 'label': v[0], 'unit': v[1], 'direction': v[2], 'description': v[3]}
                           for k, v in definitions.items()],
            'note': 'These results summarize the runs you finished. Simulator errors and environments that failed the setup check are counted separately. Missions where the agents tried but failed stay in the comparison. To study organization structure alone, keep the model, team size, and other settings the same. This table does not test whether a difference could be due to chance.'}
