"""ONE bounded native software integration gate; cognition is deterministic mock
HTTP, never inference. Uses existing Run initialization (including its separate
bounded feasibility helper), transport, Pydantic, organization and native gates.
"""
import asyncio
import copy
import json
import os
from pathlib import Path

import httpx
import pytest

from backend.app.runs import Run
from backend.app.storage import Store
from packages.contracts.models import EpisodeConfig
from packages.contracts.delegation import VERSION
from tests.research.helpers import config


MAX_TICKS = 12
MAX_SECONDS = 90
MAX_MOCK_REQUESTS = 2 * MAX_TICKS


@pytest.mark.engine
def test_one_native_objective_allows_two_independent_worker_actions(tmp_path, monkeypatch):
    root = Path(os.environ.get('HIERARCHY_V2_NATIVE_ARTIFACT_DIR', str(tmp_path/'native-gate')))
    assert not root.exists(), 'Native gate evidence must use a fresh output directory'
    requests = []
    issued = []

    async def no_get(*args, **kwargs):
        raise AssertionError('No provider metadata or model service may be contacted')

    async def post(client, url, **kwargs):
        assert url.rstrip('/').endswith('/api/chat')
        assert len(requests) < MAX_MOCK_REQUESTS, 'Bounded mock request cap'
        wire = kwargs['json']
        view = json.loads(wire['messages'][1]['content'])
        assert 'research_truth' not in json.dumps(view)
        assert 'condition_variant' not in json.dumps(view)
        requests.append(copy.deepcopy(view))
        if view.get('role') == 'coordinator':
            assert all(r['status'] == 'delivered' and r['resolved_tick'] <= view['tick']
                       for r in view['delivered_reports'])
            objectives = []
            if not view['issued_objectives']:
                report = next(r for r in view['delivered_reports'] if r['sender'] == 'Red_0')
                data = report['payload']
                controllers = [s for s in data['sessions'] if s['active'] and s['controller']]
                assert controllers and data['known']['subnet'] and report['evidence_ids']
                home = controllers[0]['hostname']
                objective = dict(version=VERSION, objective_id='native-local-investigation', revision=1,
                    worker='Red_0', goal='Investigate the observed local area and report supported findings or blockers',
                    allowed_scope={'targets': list(dict.fromkeys([home] + data['known']['subnet']))[:16],
                                   'source_hosts': [home]},
                    supporting_evidence_ids=report['evidence_ids'][:1], assigned_tick=view['tick'],
                    expires_tick=view['tick'] + 10,
                    completion_criteria='Report what the local observations establish and what remains uncertain',
                    report_every_decision=True)
                assert not any(k in objective for k in ('action', 'session', 'method', 'proposal'))
                issued.append(copy.deepcopy(objective)); objectives = [objective]
            result = {'objectives': objectives, 'cancellations': []}
        else:
            assert view['actor'] == 'Red_0' and 'suggested_action' not in view
            objective = view['delegated_objective']
            assert (objective['objective_id'], objective['revision']) == ('native-local-investigation', 1)
            finished = {r['proposal']['action'] for r in view['history']
                        if r.get('valid') and r.get('remaining_ticks', 0) == 0
                        and r.get('outcome') in ('TRUE', 'FALSE')}
            selected = next((p for label in ('InspectArtifacts', 'DiscoverRemoteSystems') if label not in finished
                             for p in view['eligible_candidates'] if p['action'] == label), None)
            failed = any(r.get('outcome') == 'FALSE' and r['proposal']['action'] != 'Sleep'
                         for r in view['history'])
            result = {'action': selected or {'action': 'Sleep', 'rationale': 'Report the observed local results'},
                'progress': {'objective_id': objective['objective_id'], 'revision': 1,
                    'status': 'blocked' if failed else 'progress',
                    'summary': 'Report actual local observations; failed steps remain blockers, not mission conclusions',
                    'basis_evidence_ids': objective['supporting_evidence_ids']}}
        return httpx.Response(200, request=httpx.Request('POST', url), json={
            'model': 'mock-only-native-gate', 'message': {'content': json.dumps(result)},
            'prompt_eval_count': 10, 'eval_count': 4, 'done': True})

    monkeypatch.setattr(httpx.AsyncClient, 'post', post)
    monkeypatch.setattr(httpx.AsyncClient, 'get', no_get)

    async def check():
        data = config(variant='seeded', recipe='investigate', workers=1,
                      architecture='hierarchy', investigation_layout='seeded_v2')
        data['team']['hierarchy_mode'] = 'objective_delegation_v2'
        data['purpose'] = 'exploration'
        data['schedule']['max_ticks'] = MAX_TICKS
        data['cognition'].update(provider='ollama', model='mock-only-native-gate', scripted_policy='legacy',
                                context_mode='raw', max_context_bytes=128000, max_team_tokens=1000000)
        run = Run(EpisodeConfig.model_validate(data), Store(root))
        receipt = {'gate': 'FAIL', 'execution_mode': 'MOCK_COGNITION_REAL_CC4',
                   'live_inference': False, 'scientific_evaluation': False,
                   'max_ticks': MAX_TICKS, 'wall_seconds': MAX_SECONDS, 'max_mock_requests': MAX_MOCK_REQUESTS}
        process = None
        try:
            async with asyncio.timeout(MAX_SECONDS):
                await run.initialize()
                process = run.engine.process
                assert run.actors == ['Red_0']
                for _ in range(MAX_TICKS):
                    await run.advance()
                    assert run.meta['status'] != 'errored', run.meta.get('error')
                    completed = [dict(a, frame_tick=f['tick']) for f in run.frames for a in f['actions']
                                 if a['actor'] == 'Red_0' and a.get('lifecycle') == 'completed'
                                 and a['proposal']['action'] in ('InspectArtifacts', 'DiscoverRemoteSystems')]
                    distinct = {a['proposal']['action'] for a in completed if a['valid']}
                    last_completion = max((a['frame_tick'] for a in completed), default=0)
                    delivered = [m for m in run.bus.messages if m['kind'] == 'report'
                                 and m['status'] == 'delivered' and m['created_tick'] >= last_completion
                                 and m['payload'].get('objective_progress', {}).get('worker_claim')]
                    if len(distinct) == 2 and delivered:
                        break
                    assert run.meta['status'] != 'completed', 'Native run ended before the bounded gate was met'
                assert len(issued) == 1
                assert distinct == {'InspectArtifacts', 'DiscoverRemoteSystems'}
                assert completed and all(a['valid'] and a['outcome'] in ('TRUE','FALSE') for a in completed)
                assert all(not a.get('gate_rejection') for a in completed)
                assert all(m['recipient'] == 'Coordinator' and m['created_tick'] < m['resolved_tick']
                           for m in delivered)
                for frame in run.frames:
                    for a in frame['actions']:
                        if a['proposal']['action'] == 'Sleep': continue
                        assert a['proposal']['action'] in ('InspectArtifacts','DiscoverRemoteSystems')
                        assert a['proposal']['source_host'] == issued[0]['allowed_scope']['source_hosts'][0]
                        assert a['proposal']['target'] in issued[0]['allowed_scope']['targets']
                    assert set(frame['private_views']) == {'Red_0'}
                assert run.frames[-1]['tick'] > last_completion
                assert len(requests) == run.cognition.calls
                assert run.cognition.used == 14 * len(requests)
                worker_views = [v for v in requests if v.get('actor') == 'Red_0']
                assert len(worker_views) >= 2
                assert {v['delegated_objective']['objective_id'] for v in worker_views} == {issued[0]['objective_id']}
                assert all(v['delegated_objective']['revision'] == 1 for v in worker_views)
                assert run.cognition.unknown_usage == 0
                receipt.update(gate='PASS', run_id=run.id, ticks=run.meta['tick'],
                    objective=issued[0], executed_actions=completed, reports=delivered,
                    provider=run.cognition.summary(), actual_native_mission_success=run.frames[-1]['score']['mission_success'],
                    followup_frame=str(run.directory/'frames'/f"{run.meta['tick']:06d}.json"),
                    native_qualification_helper=json.loads((run.directory/'qualification.json').read_text()),
                    evidence_path=str(run.directory))
        finally:
            await run.stop()
            receipt['engine_reaped'] = process is not None and process.returncode is not None
            run.store.write_json(root/'native-gate-result.json', receipt)
        assert receipt['engine_reaped'], 'Owned native child must be reaped'
    asyncio.run(check())
