import asyncio
import json

import httpx
import pytest

from backend.app.runs import RunManager, Run
from backend.app.storage import Store
from packages.contracts.models import EpisodeConfig
from tests.research.helpers import config


@pytest.mark.engine
@pytest.mark.parametrize('architecture',['independent','swarm','hierarchy'])
def test_resume_is_same_id_latest_only_and_concurrent_clicks_are_idempotent(tmp_path,monkeypatch,architecture):
    async def no_http(*a,**kw):raise AssertionError('No paid calls')
    monkeypatch.setattr(httpx.AsyncClient,'post',no_http)
    async def check():
        manager=RunManager(Store(tmp_path))
        try:
            original=await manager.create(EpisodeConfig.model_validate(config(workers=2,architecture=architecture)))
            rid=original['id'];run=manager.get(rid)
            await run.advance();await run.advance();await run.stop()
            old_config=(run.directory/'config.json').read_bytes()
            with pytest.raises(ValueError,match='latest checkpoint'):
                await manager.resume(rid,1)
            results=await asyncio.gather(manager.resume(rid),manager.resume(rid),manager.resume(rid))
            assert all(r['id']==rid and r['status']=='paused' for r in results)
            assert len(manager.store.list())==1
            assert len(manager.get(rid).meta['resume_history'])==1
            assert manager.get(rid).meta.get('parent_run_id') is None
            assert (run.directory/'config.json').read_bytes()==old_config
            await manager.get(rid).advance()
            assert manager.get(rid).meta['tick']==3
            assert manager.get(rid).cognition.calls==0
        finally:await manager.close()
    asyncio.run(check())


@pytest.mark.engine
def test_resume_updates_original_test_attempt_and_old_links_resolve(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from backend.app.api import create_app
    from backend.app.batches import Batch
    from tests.test_test_isolation import plan
    async def no_http(*a,**kw):raise AssertionError('No paid calls')
    monkeypatch.setattr(httpx.AsyncClient,'post',no_http)
    alias='a'*32
    with TestClient(create_app(tmp_path)) as client:
        store=client.app.state.store;manager=client.app.state.manager
        batch=Batch.create(store,plan())
        state=batch.read();job=state['jobs'][0]
        async def prepare():
            ownership={k:job[k] for k in ['job_id','test_id','test_name','organization_id','organization_name']}
            ownership.update(batch_id=batch.id,attempt_id='one')
            run=Run(EpisodeConfig.model_validate(job['config']),store,ownership=ownership)
            await run.initialize();manager.live[run.id]=run
            job['attempts']=[{'id':'one','run_id':run.id,'status':'running'}]
            store.write_json(batch.path,state)
            await run.advance();await run.stop()
            return run.id
        rid=client.portal.call(prepare)
        response=client.post(f'/api/runs/{rid}/resume')
        assert response.status_code==201,response.text
        assert response.json()['id']==rid
        assert response.json()['batch_id']==batch.id
        queue=client.get(f'/api/batches/{batch.id}').json()
        assert queue['jobs'][0]['attempts'][0]['status']=='paused'
        assert queue['jobs'][0]['status']=='pending'
        stepped=client.post(f'/api/runs/{rid}/step',json={})
        assert stepped.status_code==200,stepped.text
        queue=client.get(f'/api/batches/{batch.id}').json()
        assert len(queue['jobs'][0]['attempts'])==1
        assert queue['jobs'][0]['attempts'][0]['run_id']==rid
        assert queue['jobs'][0]['attempts'][0]['metrics']==stepped.json()['metrics']
        assert len(store.list())==1
        stopped=client.post(f'/api/batches/{batch.id}/stop?test_id='+job['test_id'])
        assert stopped.status_code==200,stopped.text
        assert store.get(rid)['status']=='stopped'
        assert batch.read()['jobs'][0]['attempts'][0]['status']=='stopped'


def test_archived_links_resolve_to_canonical_run_without_new_entries(tmp_path):
    from fastapi.testclient import TestClient
    from backend.app.api import create_app
    canonical='b'*32;old='a'*32
    store=Store(tmp_path)
    store.update({'id':canonical,'status':'completed','tick':1})
    store.write_json(tmp_path/'run-aliases.json',{old:canonical})
    with TestClient(create_app(tmp_path)) as client:
        response=client.get(f'/api/runs/{old}')
        assert response.status_code==200,response.text
        assert response.json()['id']==canonical
        assert len(client.get('/api/runs').json())==1


def test_queue_cannot_start_fresh_copies_of_interrupted_native_runs(tmp_path):
    from backend.app.batches import Batch
    from tests.test_test_isolation import plan
    batch=Batch.create(Store(tmp_path),plan());state=batch.read()
    state['jobs'][0]['attempts']=[{'id':'old','run_id':'a'*32,'status':'stopped'}]
    batch.store.write_json(batch.path,state)
    with pytest.raises(ValueError,match='starting fresh copies is disabled'):
        asyncio.run(batch.execute(test_id='A'))
    assert len(batch.read()['jobs'][0]['attempts'])==1
    with pytest.raises(ValueError,match='Fresh-run retries are disabled'):
        asyncio.run(batch.execute(test_id='A',technical_retries=1))


def test_exhausted_budget_cannot_be_reset_by_resume(tmp_path):
    store=Store(tmp_path);rid='a'*32
    store.update({'id':rid,'status':'completed','tick':1,'checkpoint_tick':1,'termination_reason':'token_budget'})
    with pytest.raises(ValueError,match='choose a larger total allowance'):
        asyncio.run(RunManager(store).resume(rid))
    assert len(store.list())==1


@pytest.mark.engine
def test_corrupt_resume_keeps_original_identity_status_and_evidence(tmp_path,monkeypatch):
    async def no_http(*a,**kw):raise AssertionError('No paid calls')
    monkeypatch.setattr(httpx.AsyncClient,'post',no_http)
    async def check():
        manager=RunManager(Store(tmp_path))
        try:
            meta=await manager.create(EpisodeConfig.model_validate(config(workers=1)))
            run=manager.get(meta['id']);await run.advance();await run.stop()
            before=manager.store.get(run.id)
            state=run.directory/'checkpoints/000001/service.bin'
            state.write_bytes(state.read_bytes()+b'corrupt')
            with pytest.raises(ValueError,match='corrupted'):
                await manager.resume(run.id)
            assert manager.store.get(run.id)==before
            assert len(manager.store.list())==1
        finally:await manager.close()
    asyncio.run(check())


@pytest.mark.engine
def test_budget_extension_resumes_same_run_without_changing_saved_configuration(tmp_path,monkeypatch):
    async def no_http(*a,**kw):raise AssertionError('No paid calls')
    monkeypatch.setattr(httpx.AsyncClient,'post',no_http)
    async def check():
        manager=RunManager(Store(tmp_path))
        try:
            meta=await manager.create(EpisodeConfig.model_validate(config(workers=1)))
            run=manager.get(meta['id']);await run.advance()
            base=run.config.cognition.max_team_tokens
            original_config=(run.directory/'config.json').read_bytes()
            run.cognition.used=base-2
            run.meta.update(status='completed',termination_reason='token_budget',error='fixture budget',metrics=run.cognition.summary())
            manager.store.update(run.meta);await run.engine.close()
            with pytest.raises(ValueError,match='choose a larger'):
                await manager.resume(run.id)
            with pytest.raises(ValueError,match='New total token allowance'):
                await manager.resume(run.id,token_budget=base)
            budget=base+100000
            resumed=await manager.resume(run.id,token_budget=budget)
            assert resumed['id']==run.id and resumed['status']=='paused'
            current=manager.get(run.id)
            assert current.cognition.config.max_team_tokens==budget
            assert current.budget()['remaining_team_tokens']==budget-(base-2)
            assert current.meta['metrics']['budget_extended']
            assert len(current.meta['budget_extension_history'])==1
            assert (current.directory/'config.json').read_bytes()==original_config
            again=await manager.resume(run.id,token_budget=budget)
            assert len(again['budget_extension_history'])==1
            await current.advance();await current.stop()
            restored=await manager.resume(run.id)
            assert restored['token_allowance']==budget
            assert manager.get(run.id).cognition.config.max_team_tokens==budget
            assert len(manager.store.list())==1
            assert manager.get(run.id).cognition.calls==0
        finally:await manager.close()
    asyncio.run(check())
