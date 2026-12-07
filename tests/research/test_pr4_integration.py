from tests.research.helpers import checkpoint_copy_for_test
"""PR #4 adaptation checks on native CC4; no model services permitted."""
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
from packages.contracts.models import ActionProposal


@pytest.mark.engine
@pytest.mark.parametrize('recipe',['investigate','combine','recover'])
def test_pr4_scripted_diagnostic_checkpoint_and_shared_world(tmp_path,monkeypatch,recipe):
    async def forbidden(*args,**kwargs):raise AssertionError('No paid model calls')
    monkeypatch.setattr(httpx.AsyncClient,'post',forbidden)
    async def check():
        options={'investigation_layout':'seeded_v2'}
        if recipe=='recover':options['change']={'mode':'patch_rfi','response_budget':1,'response_delay':4}
        data=config('source_denied',workers=2,architecture='hierarchy',recipe=recipe,**options)
        data['team']['hierarchy_mode']='pr4_v2'
        manager=RunManager(Store(tmp_path))
        try:
            meta=await manager.create(EpisodeConfig.model_validate(data));run=manager.get(meta['id'])
            for _ in range(10):await run.advance()
            frame=copy.deepcopy(run.frames[-1])
            branch_meta=await checkpoint_copy_for_test(manager,run.id,6);branch=manager.get(branch_meta['id'])
            for _ in range(4):await branch.advance()
            for field in ('views','actions','messages','objective_workers','coordinator'):
                assert branch.frames[-1][field]==frame[field],field
            assert run.cognition.calls==0
            assert run.meta['hierarchy_mode']=='pr4_v2'
            assert run.meta['organization_version']=='pr4-adapted-1.0'
            assert any(m['kind']=='objective' for m in frame['messages'])
            assert any(a['proposal']['action']!='Sleep' for f in run.frames for a in f['actions'])
            other=copy.deepcopy(data);other['team']['hierarchy_mode']='objectives_v2'
            other_meta=await manager.create(EpisodeConfig.model_validate(other))
            assert other_meta['world_id']==run.meta['world_id']
            for _ in range(data['schedule']['max_ticks']-10):
                if run.meta['status']=='completed':break
                await run.advance()
            assert run.meta['status']=='completed'
            assert run.frames[-1]['score']['mission_success'],run.meta
        finally:await manager.close()
    asyncio.run(check())


@pytest.mark.engine
def test_pr4_mock_openai_claims_cancellation_concurrency_usage_and_resume(tmp_path,monkeypatch):
    calls=[];active=peak=0
    async def post(client,url,**kwargs):
        nonlocal active,peak
        assert url=='https://api.openai.com/v1/responses'
        payload=kwargs['json'];view=expand_context(json.loads(payload['input']))
        assert 'research_truth' not in json.dumps(view)
        root=payload['text']['format']['schema']
        def refs(node):
            if isinstance(node,dict):
                if '$ref' in node:
                    target=root
                    for part in node['$ref'].removeprefix('#/').split('/'):target=target[part]
                for value in node.values():refs(value)
            elif isinstance(node,list):
                for value in node:refs(value)
        refs(root)
        if view.get('role')=='coordinator':
            calls.append('Coordinator');decision={'objectives':[],'cancellations':[]}
            for report in view['delivered_reports']:
                actor=report['sender'];issued=view['issued_objectives'].get(actor)
                state=view['coordinator_goal_states'].get(actor,{})
                if issued and issued['revision']==1 and state.get('state')=='completion_claimed':
                    decision['cancellations'].append({'objective_id':issued['objective_id'],'worker':actor,
                        'revision':2,'assigned_tick':view['tick'],'reason':'Review complete; reallocate.'})
                elif not issued or state.get('state')=='cancelled':
                    host=report['payload']['sessions'][0]['hostname']
                    decision['objectives'].append({'version':'hierarchy_objective_delegation_v2',
                        'objective_id':'flex_'+actor,'worker':actor,'revision':3 if issued else 1,
                        'goal':'Provide a preliminary assessment' if not issued else 'Inspect local records and report findings',
                        'allowed_scope':{'targets':[host],'source_hosts':[host]},
                        'supporting_evidence_ids':report['evidence_ids'][-1:],
                        'assigned_tick':view['tick'],'expires_tick':view['tick']+20,
                        'completion_criteria':'Return findings for coordinator review; not native mission success.',
                        'report_every_decision':True})
        else:
            calls.append(view['actor']);active+=1;peak=max(peak,active)
            await asyncio.sleep(.02);active-=1
            objective=view['delegated_objective'];inspected=any(r['proposal']['action']=='InspectArtifacts'
                and r.get('outcome')=='TRUE' and r.get('observed_tick',0)>=objective['assigned_tick'] for r in view['history'])
            complete=objective['revision']==1 or inspected
            action=ActionProposal(action='Sleep').model_dump() if complete else next(p for p in view['eligible_candidates'] if p['action']=='InspectArtifacts')
            decision={'action':action,'progress':{'objective_id':objective['objective_id'],
                'revision':objective['revision'],'status':'completed' if complete else 'progress',
                'summary':'Preliminary findings for review.' if complete else 'Inspecting local records.',
                'basis_evidence_ids':[]}}
        if 'decision' in root.get('properties',{}):decision={'decision':decision,'context_request':None}
        return httpx.Response(200,request=httpx.Request('POST',url),json={'status':'completed',
            'output':[{'type':'message','content':[{'type':'output_text','text':json.dumps(decision)}]}],
            'usage':{'input_tokens':10,'output_tokens':4}})
    monkeypatch.setattr(httpx.AsyncClient,'post',post);monkeypatch.setenv('OPENAI_API_KEY','fixture')
    async def check():
        data=config(workers=2,architecture='hierarchy');data['team']['hierarchy_mode']='pr4_v2'
        data['cognition']={'provider':'openai','model':'gpt-6-luna','worker_parallelism':2,
                           'max_team_tokens':4000000,'max_context_bytes':128000}
        manager=RunManager(Store(tmp_path))
        try:
            meta=await manager.create(EpisodeConfig.model_validate(data));run=manager.get(meta['id'])
            for _ in range(11):await run.advance()
            assert peak==2 and run.cognition.calls==len(calls) and run.cognition.used==14*len(calls)
            assert not run.frames[-1]['score']['mission_success']
            assert any(s['status']=='completion_claimed' for f in run.frames for s in f.get('objective_workers',{}).values())
            assert any(s['status']=='cancelled' for f in run.frames for s in f.get('objective_workers',{}).values())
            assert run.meta['metrics']['delegated_objectives_completed']==0
            assert run.meta['metrics']['delegated_objectives_completion_claimed']>=2
            assert run.meta['metrics']['delegated_objectives_cancelled']>=2
            saved=copy.deepcopy(run.frames[11])
            resumed=await checkpoint_copy_for_test(manager,run.id,5);branch=manager.get(resumed['id'])
            for _ in range(6):await branch.advance()
            for field in ('views','actions','messages','objective_workers','coordinator'):
                assert branch.frames[-1][field]==saved[field],field
        finally:await manager.close()
    asyncio.run(check())


@pytest.mark.engine
@pytest.mark.parametrize('bad_actor',['Coordinator','Red_0'])
def test_pr4_uses_shared_invalid_output_recovery(tmp_path,monkeypatch,bad_actor):
    from backend.app.providers import Cognition
    faults=[]
    async def complete(self,role,actor,view,schema,fallback):
        if actor==bad_actor:
            faults.append(actor)
            return []
        return fallback
    monkeypatch.setattr(Cognition,'complete',complete)
    async def check():
        data=config(workers=2,architecture='hierarchy');data['team']['hierarchy_mode']='pr4_v2'
        data['cognition']={'provider':'openai','model':'gpt-6-luna','max_team_tokens':4000000}
        manager=RunManager(Store(tmp_path))
        try:
            meta=await manager.create(EpisodeConfig.model_validate(data));run=manager.get(meta['id'])
            for _ in range(4):await run.advance()
            assert run.meta['status']!='errored' and len(faults)==2
            if bad_actor=='Coordinator':
                assert run.meta['metrics']['coordinator_protocol_errors']==1
                assert not run.organization.objectives.issued
            else:
                state=run.frames[-1]['objective_workers']['Red_0']
                assert state['status']=='blocked' and state['validation_error']
                assert run.meta['metrics']['worker_objective_protocol_errors']==1
                assert any(a['actor']=='Red_1' and a['proposal']['action']!='Sleep' for f in run.frames for a in f['actions'])
        finally:await manager.close()
    asyncio.run(check())
