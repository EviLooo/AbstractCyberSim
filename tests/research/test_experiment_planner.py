"""Planner checks use fake runs; no model calls or research experiments."""
import asyncio
import copy
import uuid

import httpx
import pytest
from pydantic import ValidationError

from backend.app.api import create_app
from backend.app.batches import Batch
from backend.app.benchmarks import action_sequence, sequence_variance, summarize_batch
from backend.app.experiment_plans import ExperimentPlan, expand_plan
from backend.app.storage import Store
from backend.app.runs import Run
from tests.research.helpers import config


def specification(repetitions=3):
    base = config(workers=2)
    return {'name': 'Comparison', 'parallelism': 2, 'tests': [
        {'id': 'investigate', 'name': 'Investigate', 'environment': base,
         'random_seed': 123, 'repetitions': repetitions,
         'organizations': [{'id': architecture, 'name': architecture,
             'team': {**base['team'], 'architecture': architecture},
             'communication': base['communication'], 'cognition': base['cognition']}
             for architecture in ('hierarchy', 'swarm')]}]}


def test_trials_are_paired_reproducible_and_use_existing_episode_settings():
    spec = specification()
    spec['tests'][0]['organizations'][1]['team']['claim_ttl'] = 9
    plan = ExperimentPlan.model_validate(spec)
    result = expand_plan(plan)
    assert result == expand_plan(plan)
    assert result['job_count'] == 6
    assert len({j['job_id'] for j in result['jobs']}) == 6
    assert len({j['config']['scenario']['world_seed'] for j in result['jobs']}) == 3
    for first, second in zip(result['jobs'][::2], result['jobs'][1::2]):
        assert first['pair_key'] == second['pair_key']
        assert first['config']['scenario'] == second['config']['scenario']
        assert first['config']['schedule']['seed'] == second['config']['schedule']['seed']
        assert first['config']['communication']['seed'] == second['config']['communication']['seed']
        assert second['config']['team']['claim_ttl'] == 9
        assert first['config']['purpose'] == 'evaluation'
    assert spec['tests'][0]['environment']['scenario']['world_seed'] == 100


def test_test_identity_and_existing_validation_are_preserved():
    spec = specification(1)
    other = copy.deepcopy(spec['tests'][0])
    other.update(id='recover', name='Another test')
    spec['tests'].append(other)
    jobs = expand_plan(ExperimentPlan.model_validate(spec))['jobs']
    assert len({j['job_id'] for j in jobs}) == 4
    assert jobs[0]['pair_key'] != jobs[2]['pair_key']
    spec['tests'][0]['organizations'][0]['team']['workers'] = 3
    with pytest.raises(ValueError, match='worker counts'):
        expand_plan(ExperimentPlan.model_validate(spec))


@pytest.mark.parametrize('change', ['repetitions', 'duplicate_test', 'duplicate_org', 'parallelism', 'bounds'])
def test_invalid_plan_bounds(change):
    spec = specification()
    if change == 'repetitions': spec['tests'][0]['repetitions'] = 0
    if change == 'duplicate_test': spec['tests'].append(spec['tests'][0])
    if change == 'duplicate_org': spec['tests'][0]['organizations'][1]['id'] = 'hierarchy'
    if change == 'parallelism': spec['parallelism'] = 17
    if change == 'bounds':
        spec['tests'] = [{**copy.deepcopy(spec['tests'][0]), 'id': str(i), 'repetitions': 1000} for i in range(6)]
    with pytest.raises(ValidationError):
        ExperimentPlan.model_validate(spec)


def test_parallel_execution_is_bounded_and_keeps_errors_out_of_success_rate(tmp_path):
    async def check():
        batch = Batch.create(Store(tmp_path), expand_plan(ExperimentPlan.model_validate(specification())))
        active, peak = 0, 0
        class FakeRun:
            def __init__(self, cfg, store):
                self.id = uuid.uuid4().hex
                self.cfg = cfg
                self.meta = {'status': 'ready'}
            async def initialize(self):
                nonlocal active, peak
                active += 1
                peak = max(peak, active)
                await asyncio.sleep(.001)
            async def advance(self):
                await asyncio.sleep(.001)
                if self.cfg.team.architecture == 'swarm':
                    raise RuntimeError('fake technical fault')
                self.meta.update(status='completed', metrics={'success': False, 'success_tick': None,
                    'charged_tokens': 0, 'duplicate_actions': 2, 'action_sequence': ['A', 'B']})
            async def stop(self):
                nonlocal active
                active -= 1
        result = await batch.execute(max_jobs=6, parallelism=2, run_factory=FakeRun)
        assert peak == 2 and active == 0
        assert result['status'] == 'completed'
        assert all(len(j['attempts']) == 1 for j in result['jobs'])
        summary = summarize_batch(result)
        hierarchy, swarm = summary['groups']
        assert hierarchy['completed'] == 3 and hierarchy['censored'] == 3
        assert hierarchy['values']['success'] == 0
        assert hierarchy['values']['success_tick'] is None
        assert hierarchy['values']['behavioral_variance'] == 0
        assert hierarchy['values']['duplicate_actions'] == 2
        assert swarm['failed'] == 3 and swarm['completed'] == 0
        assert swarm['values']['success'] is None
    asyncio.run(check())


def test_parallel_stop_keeps_unscheduled_jobs_pending_and_restarts_stopped_attempts(tmp_path):
    async def check():
        batch = Batch.create(Store(tmp_path), expand_plan(ExperimentPlan.model_validate(specification())))
        class FakeRun:
            def __init__(self, *args):
                self.id = uuid.uuid4().hex
                self.meta = {'status': 'ready'}
            async def initialize(self): await asyncio.sleep(.001)
            async def advance(self): batch.request_stop()
            async def stop(self): self.meta['status'] = 'stopped'
        result = await batch.execute(max_jobs=6, parallelism=2, run_factory=FakeRun)
        assert result['status'] == 'paused'
        assert sum(bool(j['attempts']) for j in result['jobs']) == 2
        assert all(j['status'] == 'pending' for j in result['jobs'])
    asyncio.run(check())


def test_behavioral_variance_measures_sequence_timing_and_action_parameters():
    def frame(tick, target):
        return {'tick': tick, 'actions': [{'actor': 'Red_0', 'proposal': {'action': 'Probe', 'target': target}}]}
    a = action_sequence([frame(0, 'a'), frame(1, 'a'), frame(2, 'b')])
    b = action_sequence([frame(0, 'a'), frame(1, 'b'), frame(2, 'a')])
    assert sequence_variance([a]) is None
    assert sequence_variance([a, a]) == 0
    assert sequence_variance([a, b]) == 1
    assert sequence_variance([a, a[:1]]) == .5


def test_unknown_usage_is_omitted_from_token_mean_only():
    state = {'name': 'test', 'jobs': [{'config': {'team': {'architecture': 'hierarchy'}},
        'status': 'completed', 'attempts': [{'status': 'completed',
            'metrics': {'success': True, 'charged_tokens': 100, 'unknown_usage_calls': 1}}]}]}
    group = summarize_batch(state)['groups'][0]
    assert group['values']['charged_tokens'] is None
    assert group['samples']['charged_tokens'] == 0
    assert group['values']['success'] == 1


def test_excluded_world_is_not_also_counted_as_a_technical_error():
    state = {'name': 'test', 'jobs': [{'config': {'team': {'architecture': 'hierarchy'}},
        'status': 'excluded', 'attempts': [{'status': 'errored', 'reason': 'unverified_world'}]}]}
    group = summarize_batch(state)['groups'][0]
    assert group['excluded'] == 1
    assert group['failed'] == 0
    assert group['completed'] == 0


def test_save_preserves_attempts_and_updates_execution_preferences(tmp_path):
    store = Store(tmp_path)
    spec = specification(1)
    batch = Batch.create(store, expand_plan(ExperimentPlan.model_validate(spec)))
    state = batch.read()
    state['jobs'][0]['attempts'] = [{'run_id': 'a'*32, 'status': 'completed'}]
    store.write_json(batch.path, state)
    spec.update(name='Renamed comparison', parallelism=4)
    saved = Batch.create(store, expand_plan(ExperimentPlan.model_validate(spec)))
    assert saved.id == batch.id
    assert saved.read()['planner_spec']['parallelism'] == 4
    assert saved.read()['name'] == 'Renamed comparison'
    assert saved.read()['jobs'][0]['attempts'] == state['jobs'][0]['attempts']


def test_restart_preserves_terminal_results_and_requeues_interrupted_trials(tmp_path):
    store = Store(tmp_path)
    batch = Batch.create(store, expand_plan(ExperimentPlan.model_validate(specification(1))))
    state = batch.read()
    state['status'] = 'running'
    for index, status in enumerate(('completed', 'running')):
        run_id = str(index+1)*32
        store.update({'id': run_id, 'status': status, 'tick': 0, 'metrics': {'success': True}})
        state['jobs'][index].update(status='running', attempts=[{'run_id': run_id, 'status': 'running'}])
    store.write_json(batch.path, state)
    store.recover()
    batch.recover()
    recovered = batch.read()
    assert recovered['status'] == 'paused'
    assert recovered['jobs'][0]['status'] == 'completed'
    assert recovered['jobs'][0]['attempts'][0]['status'] == 'completed'
    assert recovered['jobs'][1]['status'] == 'pending'
    assert recovered['jobs'][1]['attempts'][0]['status'] == 'interrupted'


def test_preview_save_reopen_and_results_are_idle(tmp_path):
    async def check():
        app = create_app(tmp_path)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
            spec = specification()
            assert (await client.post('/api/experiment-plans/preview', json=spec)).json()['job_count'] == 6
            response = await client.post('/api/experiment-plans', json=spec)
            assert response.status_code == 201
            batch = response.json()
            assert batch['planner_spec']['parallelism'] == 2
            assert (await client.get('/api/batches')).json()[0]['id'] == batch['id']
            assert (await client.get('/api/batches/'+batch['id'])).json() == batch
            results = (await client.get('/api/batches/'+batch['id']+'/results')).json()
            assert len(results['groups']) == 2
            assert {m['id'] for m in results['benchmarks']} == {
                'success', 'success_tick', 'charged_tokens', 'behavioral_variance', 'execution_seconds'}
            assert (await client.get('/api/runs')).json() == []
            blocked = await client.post('/api/batches/'+batch['id']+'/execute', json={})
            assert blocked.status_code == 409
            invalid = await client.post('/api/batches/'+batch['id']+'/execute', json={'confirm_execution': True, 'parallelism': 17})
            assert invalid.status_code == 422
    asyncio.run(check())


@pytest.mark.engine
def test_two_planned_trials_use_separate_native_engines(tmp_path):
    async def check():
        spec = specification(1)
        spec['tests'][0]['environment'] = config(recipe='linear_control', workers=2)
        batch = Batch.create(Store(tmp_path), expand_plan(ExperimentPlan.model_validate(spec)))
        active, peak = 0, 0
        class CountedRun(Run):
            async def initialize(self):
                nonlocal active, peak
                active += 1
                peak = max(peak, active)
                return await super().initialize()
            async def stop(self):
                nonlocal active
                result = await super().stop()
                active -= 1
                return result
        state = await batch.execute(max_jobs=2, parallelism=2, run_factory=CountedRun)
        assert state['status'] == 'completed'
        assert peak == 2 and active == 0
        attempts = [j['attempts'][0] for j in state['jobs']]
        assert len({a['run_id'] for a in attempts}) == 2
        assert all(a['status'] == 'completed' for a in attempts)
        assert all('action_sequence' in a['metrics'] for a in attempts)
        assert all(batch.store.get(a['run_id'])['batch_id'] == batch.id for a in attempts)
        assert all(batch.store.path(a['run_id']).is_relative_to(batch.directory/'tests') for a in attempts)
        assert not (batch.store.root/'runs').exists()
    asyncio.run(check())
