"""Versioned benchmark registry. Add or change metrics here, independently of the UI."""
from collections import Counter
from statistics import mean

from backend.app.storage import digest


BENCHMARKS = {
    'success': ('Mission success rate', 'fraction', 'higher', 'Mean of completed mission success flags.'),
    'success_tick': ('Time to completion', 'steps', 'lower', 'Mean steps to first mission success; unsuccessful runs are censored and excluded from this mean.'),
    'charged_tokens': ('Token consumption', 'tokens', 'lower', 'Mean total charged API tokens per completed trial, including unsuccessful missions. Unknown usage is omitted.'),
    'behavioral_variance': ('Behavioral variance', 'variance', 'lower', 'Mean unbiased categorical variance of per-tick joint action signatures across trials, padding ended trials with END. Requires two trials.'),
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
    for job in state['jobs']:
        key = (job.get('test_id', 'legacy'), job.get('organization_id', job['config']['team']['architecture']))
        group = groups.setdefault(key, {'test_id': key[0], 'test_name': job.get('test_name', state['name']),
            'organization_id': key[1], 'organization_name': job.get('organization_name', key[1]),
            'planned': 0, 'completed': 0, 'failed': 0, 'excluded': 0, 'rows': []})
        group['planned'] += 1
        if job['status'] == 'excluded':
            group['excluded'] += 1
        if not job['attempts']:
            continue
        attempt = job['attempts'][-1]
        if attempt['status'] == 'errored':
            group['failed'] += 1
        if job['status'] == 'completed' and attempt['status'] == 'completed':
            group['completed'] += 1
            group['rows'].append(attempt.get('metrics', {}))
    # Existing scalar engine benchmarks become columns automatically.
    numeric = {k for g in groups.values() for r in g['rows'] for k, v in r.items()
               if isinstance(v, (int, float)) and not k.endswith('version')}
    definitions = dict(BENCHMARKS)
    for key in sorted(numeric - definitions.keys()):
        definitions[key] = (key.replace('_', ' ').capitalize(), 'value', 'neutral', 'Mean of the existing engine metric over completed trials with recorded values.')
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
        group.update(values=values, samples=samples, censored=sum(not r.get('success') for r in rows))
        output.append(group)
    return {'formula_version': 'planner_benchmarks_v1', 'groups': output,
            'benchmarks': [{'id': k, 'label': v[0], 'unit': v[1], 'direction': v[2], 'description': v[3]}
                           for k, v in definitions.items()],
            'note': 'Descriptive comparison of these configured conditions. Technical errors and unverified worlds are excluded; mission failures are retained. Different team sizes or settings introduce additional variables. This does not replace frozen-study qualification or significance testing.'}
