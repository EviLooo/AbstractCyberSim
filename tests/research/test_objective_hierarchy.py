from tests.research.helpers import checkpoint_copy_for_test
import asyncio
import copy
import json

import httpx
import pytest

from backend.app.runs import RunManager
from backend.app.storage import Store
from packages.contracts.models import EpisodeConfig
from tests.research.helpers import config
from backend.app.context import expand_context
from backend.app.objectives import in_scope
from backend.app.research_policy import ResearchPolicy


@pytest.mark.engine
@pytest.mark.parametrize('recipe', ['linear_control', 'investigate', 'combine', 'recover'])
def test_scripted_objective_hierarchy_native_and_resume(tmp_path, monkeypatch, recipe):
    async def no_http(*args, **kwargs):
        raise AssertionError('No paid model calls allowed')
    monkeypatch.setattr(httpx.AsyncClient, 'post', no_http)
    async def check():
        options = {'investigation_layout': 'seeded_v2'}
        if recipe == 'recover':
            options['change'] = {'mode': 'patch_rfi', 'response_budget': 1, 'response_delay': 4}
        data = config('source_denied', recipe=recipe, workers=4, architecture='hierarchy', **options)
        data['team']['hierarchy_mode'] = 'objectives_v2'
        manager = RunManager(Store(tmp_path))
        try:
            meta = await manager.create(EpisodeConfig.model_validate(data))
            run = manager.get(meta['id'])
            for _ in range(12):
                await run.advance()
            saved = copy.deepcopy(run.frames[12])
            branch_meta = await checkpoint_copy_for_test(manager,run.id, 8)
            branch = manager.get(branch_meta['id'])
            for _ in range(4):
                await branch.advance()
            for field in ['actions', 'views', 'messages', 'coordinator', 'objective_workers', 'objective_events']:
                assert branch.frames[-1][field] == saved[field], field
            for _ in range(data['schedule']['max_ticks'] - 12):
                if run.meta['status'] == 'completed':
                    break
                await run.advance()
            assert run.frames[-1]['score']['mission_success'], run.meta
            assert run.cognition.calls == 0
            assert run.meta['organization_version'] == '2.1'
            assert run.meta['metrics']['organization_rejections'] == 0
            assert any(m['kind']=='objective' for m in run.frames[-1]['messages'])
        finally:
            await manager.close()
    asyncio.run(check())


@pytest.mark.engine
def test_mock_openai_objectives_parallel_transport_and_private_context(tmp_path, monkeypatch):
    calls, decisions, policies = [], [], {}
    active = peak = 0
    async def post(client, url, **kwargs):
        nonlocal active, peak
        assert url == 'https://api.openai.com/v1/responses'
        request = kwargs['json']
        view = expand_context(json.loads(request['input']))
        assert 'research_truth' not in json.dumps(view)
        if view.get('role') == 'coordinator':
            calls.append('Coordinator')
            output = {}
            for report in view['delivered_reports']:
                actor, payload = report['sender'], report['payload']
                old = view['issued_objectives'].get(actor)
                status = payload.get('objective_status', {}).get('status')
                if old and status == 'active':
                    continue
                if old:
                    target = next((p['target'] for p in payload['candidates']
                                   if p['action']=='DiscoverNetworkServices'), None)
                    if not target:
                        continue
                    goal = 'gain_access'
                else:
                    target = payload['sessions'][0]['hostname']
                    goal = 'investigate_host'
                output[actor] = {'goal':goal, 'target':target,
                    'scope': list(dict.fromkeys([target]+[s['hostname'] for s in payload['sessions']])),
                    'instructions':'Investigate this objective autonomously.', 'max_steps':12,
                    'max_ticks':30, 'evidence_ids':report['evidence_ids'][-16:]}
        else:
            actor = view['actor']
            calls.append(actor)
            state = view['objective_state']
            policy = policies.setdefault(actor, ResearchPolicy('evidence_controller'))
            options = [p for p in view['eligible_candidates'] if in_scope(p, state['task']['objective'], view)]
            ranked, _ = policy.rank(view, options, view['beliefs']['tick'])
            proposal = ranked[0] if ranked else {'action':'Sleep'}
            output = {'objective_id':state['objective_id'], 'status':'active' if ranked else 'blocked',
                      'note':'Using my local evidence.', 'proposal':proposal}
            decisions.append((state['objective_id'], proposal['action']))
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0.02)
            active -= 1
        schema = request['text']['format']['schema']
        if 'decision' in schema.get('properties', {}):
            output = {'decision':output, 'context_request':None}
        return httpx.Response(200, request=httpx.Request('POST',url), json={
            'status':'completed','output':[{'type':'message','content':[{'type':'output_text','text':json.dumps(output)}]}],
            'usage':{'input_tokens':10,'output_tokens':4}})
    monkeypatch.setattr(httpx.AsyncClient, 'post', post)
    monkeypatch.setenv('OPENAI_API_KEY','fixture')
    async def check():
        data = config(workers=2, architecture='hierarchy', investigation_layout='seeded_v2')
        data['team']['hierarchy_mode'] = 'objectives_v2'
        data['cognition'] = {'provider':'openai','model':'gpt-6-luna','worker_parallelism':2,
                             'max_team_tokens':4000000,'max_context_bytes':128000}
        manager = RunManager(Store(tmp_path))
        try:
            meta = await manager.create(EpisodeConfig.model_validate(data))
            run = manager.get(meta['id'])
            for _ in range(14):
                await run.advance()
            assert peak == 2
            assert run.cognition.calls == len(calls)
            assert run.cognition.used == 14 * len(calls)
            assert run.meta['metrics']['organization_rejections'] == 0
            assert calls.count('Coordinator') < 13
            assert run.meta['metrics']['delegated_objectives_completed'] >= 2
            assert any(len({action for identity,action in decisions if identity==task}) >= 2
                       for task,_ in decisions), decisions
        finally:
            await manager.close()
    asyncio.run(check())


@pytest.mark.engine
def test_objectives_follow_actual_report_and_assignment_delivery_delay(tmp_path, monkeypatch):
    async def no_http(*args, **kwargs):
        raise AssertionError('No model calls allowed')
    monkeypatch.setattr(httpx.AsyncClient, 'post', no_http)
    async def check():
        data = config(workers=2, architecture='hierarchy', investigation_layout='seeded_v2')
        data['team']['hierarchy_mode'] = 'objectives_v2'
        data['communication']['extra_delay'] = 2
        manager = RunManager(Store(tmp_path))
        try:
            meta = await manager.create(EpisodeConfig.model_validate(data))
            run = manager.get(meta['id'])
            for _ in range(7):
                await run.advance()
            assert all(a['proposal']['action']=='Sleep' for f in run.frames[1:7] for a in f['actions'])
            assert any(a['proposal']['action']!='Sleep' for a in run.frames[7]['actions'])
            first = next(m for m in run.frames[-1]['messages'] if m['kind']=='objective')
            assert first['created_tick']==4 and first['resolved_tick']==7
            assert run.cognition.calls == 0
        finally:
            await manager.close()
    asyncio.run(check())


@pytest.mark.engine
@pytest.mark.parametrize('bad_actor', ['Red_1','Coordinator'])
def test_invalid_decisions_do_not_abort_team_and_remain_visible(tmp_path,monkeypatch,bad_actor):
    from backend.app.providers import Cognition
    from packages.contracts.objectives import Objective
    bad_calls=[]
    async def complete(self,role,actor,view,schema,fallback):
        if actor==bad_actor:
            bad_calls.append(actor)
            if actor=='Coordinator': return []
            return {'objective_id':view['objective_state']['objective_id'],'status':'completed',
                    'note':'The scan and probe are enough.', 'proposal':{'action':'Sleep'}}
        if actor=='Coordinator':
            if view['issued_objectives']: return {}
            return {r['sender']:Objective(goal='gain_access' if r['sender']==bad_actor else 'inspect_artifacts',
                    target=view['mission']['target_names'][0] if r['sender']==bad_actor else r['payload']['sessions'][0]['hostname'],
                    scope=[view['mission']['target_names'][0],r['payload']['sessions'][0]['hostname']],
                    instructions='Follow the explicit completion requirement.').model_dump() for r in view['delivered_reports']}
        return fallback
    monkeypatch.setattr(Cognition,'complete',complete)
    async def check():
        data=config(workers=2,architecture='hierarchy')
        data['team']['hierarchy_mode']='objectives_v2'
        data['cognition']={'provider':'openai','model':'gpt-6-luna','max_team_tokens':4000000}
        manager=RunManager(Store(tmp_path))
        try:
            meta=await manager.create(EpisodeConfig.model_validate(data));run=manager.get(meta['id'])
            for _ in range(5): await run.advance()
            assert run.meta['tick']==5 and run.meta['status']!='errored'
            assert len(bad_calls)==2
            if bad_actor=='Coordinator':
                assert run.meta['metrics']['coordinator_protocol_errors']==1
                assert not run.organization.objectives.issued
                assert run.organization.objectives.coordinator_error
            else:
                states=run.frames[-1]['objective_workers']
                assert states['Red_1']['status']=='blocked' and states['Red_1']['validation_error']
                assert states['Red_0']['status']=='completed'
                assert run.meta['metrics']['worker_objective_protocol_errors']==1
        finally: await manager.close()
    asyncio.run(check())


@pytest.mark.engine
@pytest.mark.parametrize('old_version,fingerprint',[
    ('2.0','5c9d77a1ac91b9a68750aaf0d58bbb7d0ec9daddc2c69e80c3191999bf18dac6'),
    ('2.1','59b4f6eed0eef37b5da9257a717b1baa05956bea376c161713777fea3e48da6a')])
def test_reviewed_20_checkpoint_restores_as_21_without_model_calls(tmp_path,monkeypatch,old_version,fingerprint):
    import backend.app.checkpoints as checkpoints
    async def no_http(*args, **kwargs): raise AssertionError('No paid calls allowed')
    monkeypatch.setattr(httpx.AsyncClient,'post',no_http)
    async def check():
        data=config(workers=2,architecture='hierarchy')
        data['team']['hierarchy_mode']='objectives_v2'
        manager=RunManager(Store(tmp_path))
        try:
            meta=await manager.create(EpisodeConfig.model_validate(data));run=manager.get(meta['id'])
            for _ in range(5): await run.advance()
            run.meta['organization_version']=old_version
            for state in run.organization.objectives.workers.values():
                for field in ('completion_requirement','steps_remaining','ticks_remaining'):
                    state.pop(field,None)
            with monkeypatch.context() as old:
                old.setattr(checkpoints,'execution_fingerprint',lambda:fingerprint)
                await run.save_checkpoint()
            meta=await checkpoint_copy_for_test(manager,run.id,5);branch=manager.get(meta['id'])
            assert meta['organization_version']=='2.1' and meta['parent_organization_version']==old_version
            await branch.advance()
            assert branch.meta['tick']==6 and branch.cognition.calls==0
        finally: await manager.close()
    asyncio.run(check())


@pytest.mark.engine
def test_remote_assessment_completes_on_native_scan_and_probe_without_login(tmp_path,monkeypatch):
    from backend.app.providers import Cognition
    from packages.contracts.objectives import Objective
    async def complete(self,role,actor,view,schema,fallback):
        if actor=='Coordinator':
            r=view['delivered_reports'][0];p=r['payload'];old=view['issued_objectives'].get('Red_0')
            entry=p['sessions'][0]['hostname']
            if not old:
                return {'Red_0':Objective(goal='inspect_artifacts',target=entry,scope=[entry],instructions='Inspect local notes.').model_dump()}
            if old['objective']['goal']=='inspect_artifacts' and p['objective_status']['status']=='completed':
                leads=[lead for e in p['research_evidence'] for lead in e.get('leads',[])+([e['lead']] if e.get('lead') else [])]
                target=next(lead['address'] for lead in leads if lead.get('hostname')=='public_access_zone_subnet_server_host_0')
                return {'Red_0':Objective(goal='assess_services',target=target,scope=[entry,target],instructions='Assess remote services, not local files.').model_dump()}
            return {}
        state=view['objective_state'];task=state['task']['objective']
        if task['goal']=='inspect_artifacts':
            proposal=next(p for p in view['eligible_candidates'] if p['action']=='InspectArtifacts')
        else:
            scanned=any(r['proposal']['action']=='DiscoverNetworkServices' and r['proposal'].get('target')==task['target'] and r.get('outcome')=='TRUE' for r in view['history'])
            proposal=next(p for p in view['eligible_candidates'] if p['action']==('Probe' if scanned else 'DiscoverNetworkServices') and p['target']==task['target'] and (not scanned or p.get('probe')=='service_behavior'))
        return {'objective_id':state['objective_id'],'status':'active','note':'Following explicit criteria.','proposal':proposal}
    monkeypatch.setattr(Cognition,'complete',complete)
    async def check():
        data=config(workers=1,architecture='hierarchy');data['team']['hierarchy_mode']='objectives_v2'
        data['cognition']={'provider':'openai','model':'gpt-6-luna','max_team_tokens':4000000}
        manager=RunManager(Store(tmp_path))
        try:
            meta=await manager.create(EpisodeConfig.model_validate(data));run=manager.get(meta['id'])
            for _ in range(10): await run.advance()
            state=run.frames[-1]['objective_workers']['Red_0']
            assert state['objective']['goal']=='assess_services' and state['status']=='completed'
            assert len(run.memory['Red_0'].view['sessions'])==1
            assert any(r['kind']=='probe' for r in run.memory['Red_0'].research_evidence)
            assert run.meta['metrics']['worker_objective_protocol_errors']==0
        finally: await manager.close()
    asyncio.run(check())
