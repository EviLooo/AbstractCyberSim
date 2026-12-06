"""Placement coverage and native feasibility; no provider calls."""
import asyncio
import json

import pytest

from backend.app.bridge import EngineBridge
from backend.app.runs import Run
from backend.app.storage import Store
from packages.contracts.models import EpisodeConfig
from packages.contracts.capabilities import profiles
from packages.engine_worker.cc4.research.layout import placement
from tests.research.helpers import config, finish, ip, action, evidence


def test_layout_coverage_determinism_and_historical_default():
    layouts = [placement(seed) for seed in range(100)]
    assert layouts == [placement(seed) for seed in range(100)]
    assert len({x['roles']['bridge'] for x in layouts}) == 3
    assert len({x['roles'][x['credential_holder']] for x in layouts}) == 3
    for x in layouts:
        assert len(set(x['roles'].values())) == 3
        assert x['credential_holder'] in x['roles']
        assert len({r for r, _ in x['decoys']} | {x['credential_holder']}) == 3
        assert {kind for _, kind in x['decoys']} == {'invalid', 'wrong_scope'}
    assert config()['scenario']['research']['investigation_layout'] == 'legacy_v1'
    default = next(p for p in profiles() if p['id'] == 'enterprise_cc4_research')
    assert default['default_config']['scenario']['research']['investigation_layout'] == 'seeded_v2'


@pytest.mark.engine
@pytest.mark.parametrize('variant', ['import_enabled', 'import_disabled', 'source_denied', 'ssh_hardened'])
def test_seeded_world_native_witness_and_private_discoverability(tmp_path, variant):
    async def check():
        bridge = EngineBridge(tmp_path / 'native.log', 'enterprise_cc4_research')
        try:
            await bridge.start()
            # Three placements per condition cover each possible credential host.
            seen = set()
            for seed in range(100):
                layout = placement(seed)
                host = layout['roles'][layout['credential_holder']]
                if host in seen:
                    continue
                seen.add(host)
                cfg = config(variant, workers=2, investigation_layout='seeded_v2',
                             seed_namespaces={'recipe': seed, 'event': seed})
                initial = await bridge.call('create', config=cfg)
                truth = initial['truth']['research_truth']
                assert truth['version'] == '2.0'
                roles, tokens, artifacts = truth['roles'], truth['tokens'], truth['artifacts']
                assert len(tokens) == 3
                assert sum(t['valid'] and t['host'] == roles['archive_target'] for t in tokens.values()) == 1
                assert len([a for records in artifacts.values() for a in records if 'token_ref' in a['public']]) == 3
                for entry in ('entry', 'split_entry'):
                    leads = {v['hostname'] for a in artifacts[roles[entry]] for v in a['public'].get('leads', [])}
                    assert set(layout['roles'].values()) <= leads
                for view in initial['views'].values():
                    assert not view['possessed_tokens']
                    assert 'credential_holder' not in json.dumps(view)
                witness = await bridge.call('qualify', config=cfg)
                assert witness['status'] == 'native_witness_validated', witness
                assert witness['world_id'] == initial['world']['world_id']
                assert witness['final_score']['mission_success']
                cfg['team']['architecture'] = 'hierarchy'
                again = await bridge.call('create', config=cfg)
                assert again['world']['world_id'] == initial['world']['world_id']
                assert len(again['truth']['hosts']) == len(initial['truth']['hosts'])
                if len(seen) == 3:
                    break
            assert len(seen) == 3
        finally:
            await bridge.close()
    asyncio.run(check())


@pytest.mark.engine
@pytest.mark.parametrize('architecture', ['hierarchy', 'swarm'])
def test_seeded_layout_scripted_team_end_to_end(tmp_path, architecture):
    async def check():
        cfg = config('source_denied', workers=4, architecture=architecture,
                     investigation_layout='seeded_v2', seed_namespaces={'recipe': 1, 'event': 1})
        run = Run(EpisodeConfig.model_validate(cfg), Store(tmp_path))
        try:
            await run.initialize()
            for _ in range(cfg['schedule']['max_ticks']):
                if run.meta['status'] == 'completed':
                    break
                await run.advance()
            assert run.frames[-1]['score']['mission_success'], run.meta
            assert run.cognition.calls == 0
        finally:
            await run.stop()
    asyncio.run(check())


@pytest.mark.engine
def test_seeded_credentials_require_inspection_and_decoys_fail_natively(tmp_path):
    async def check():
        bridge = EngineBridge(tmp_path / 'credentials.log', 'enterprise_cc4_research')
        try:
            await bridge.start()
            cfg = config('ssh_hardened', investigation_layout='seeded_v2')
            frame = await bridge.call('create', config=cfg)
            truth = frame['truth']['research_truth']
            target = truth['roles']['archive_target']
            target_ip = ip(frame, target)
            # Read every possible holder through ordinary, owned native sessions.
            frame = await finish(bridge, {'action': 'InspectArtifacts', 'target': truth['roles']['entry']})
            for role in ('bridge', 'archive', 'app'):
                host = truth['roles'][role]
                address = ip(frame, host)
                frame = await finish(bridge, {'action': 'DiscoverNetworkServices', 'target': address})
                frame = await finish(bridge, {'action': 'AttemptAccess', 'target': address, 'method': 'ssh_weak_auth'})
                assert action(frame)['outcome'] == 'TRUE'
                shell = next(s['id'] for s in frame['views']['Red_0']['sessions'] if s['hostname'] == host)
                frame = await finish(bridge, {'action': 'InspectArtifacts', 'target': host, 'session': shell})
                assert all('valid' not in e and 'credential_holder' not in e for e in evidence(frame))
            assert set(frame['views']['Red_0']['possessed_tokens']) == set(truth['tokens'])
            assert not frame['views']['Red_1']['possessed_tokens']
            frame = await finish(bridge, {'action': 'DiscoverNetworkServices', 'target': target_ip})
            for ref, definition in sorted(truth['tokens'].items(), key=lambda item: item[1]['valid'] and item[1]['host'] == target):
                frame = await finish(bridge, {'action': 'AttemptAccess', 'target': target_ip,
                                             'method': 'credential_login', 'token_ref': ref})
                expected = 'TRUE' if definition['valid'] and definition['host'] == target else 'FALSE'
                assert action(frame)['outcome'] == expected
        finally:
            await bridge.close()
    asyncio.run(check())
