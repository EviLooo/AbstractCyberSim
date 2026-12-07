import asyncio
import copy
import uuid

import httpx
import pytest

from backend.app.batches import Batch
from backend.app.storage import Store
from backend.app.experiment_plans import ExperimentPlan,expand_plan
from backend.app.api import create_app
from tests.research.helpers import config


def plan(live_sibling=False):
    cfg=config(workers=1)
    tests=[]
    for identity,name in [('A','Alpha'),('B','Beta')]:
        orgs=[]
        for i in range(2):
            orgs.append({'id':str(i),'name':'Team '+str(i),'team':cfg['team'],
                'cognition':{'provider':'openai','model':'fixture'} if identity=='B' and live_sibling else cfg['cognition'],
                'communication':cfg['communication'],'schedule_mode':'per_worker'})
        tests.append({'id':identity,'name':name,'environment':cfg,'organizations':orgs,'repetitions':1,'random_seed':101})
    return expand_plan(ExperimentPlan.model_validate({'name':'Controls','tests':tests}))


class FakeRun:
    def __init__(self,cfg,store):
        self.id=uuid.uuid4().hex;self.name=cfg.name
        self.meta={'status':'ready','termination_reason':None}
    async def initialize(self):pass
    async def advance(self):self.meta.update(status='completed',termination_reason='mission_success',metrics={'success':True})
    async def stop(self):
        if self.meta['status'] not in ('completed','errored','stopped'):
            self.meta.update(status='stopped',termination_reason='user_stop')


def test_only_selected_test_executes_and_unrelated_live_provider_needs_no_authorization(tmp_path):
    batch=Batch.create(Store(tmp_path),plan(live_sibling=True));seen=[]
    class Selected(FakeRun):
        def __init__(self,cfg,store):super().__init__(cfg,store);seen.append(cfg.name)
    state=asyncio.run(batch.execute(test_id='A',max_jobs=100,run_factory=Selected))
    assert len(seen)==2 and all(name.startswith('Alpha') for name in seen)
    assert all(j['status']=='completed' for j in state['jobs'] if j['test_id']=='A')
    assert all(j['status']=='pending' and not j['attempts'] for j in state['jobs'] if j['test_id']=='B')
    with pytest.raises(ValueError,match='not in'):asyncio.run(batch.execute(test_id='unknown',run_factory=Selected))


def test_stopping_one_test_keeps_sibling_running(tmp_path):
    batch=Batch.create(Store(tmp_path),plan())
    async def check():
        entered=asyncio.Event()
        class Controlled(FakeRun):
            async def advance(self):
                if self.name.startswith('Alpha'):
                    entered.set()
                    while not batch.stopping('A'):await asyncio.sleep(.001)
                else:await super().advance()
        task=asyncio.create_task(batch.execute(max_jobs=4,parallelism=2,run_factory=Controlled))
        await entered.wait();batch.request_stop('A');state=await task
        assert batch.stopping('A') and not batch.stopping('B') and not batch.stopping()
        assert all(j['status']=='pending' for j in state['jobs'] if j['test_id']=='A')
        assert all(j['status']=='completed' for j in state['jobs'] if j['test_id']=='B')
    asyncio.run(check())


def test_deleting_finished_test_while_sibling_runs_does_not_lose_executor_updates(tmp_path):
    batch=Batch.create(Store(tmp_path),plan())
    async def check():
        entered=asyncio.Event();release=asyncio.Event()
        class Controlled(FakeRun):
            async def advance(self):
                if self.name.startswith('Beta'):
                    entered.set();await release.wait()
                await super().advance()
        task=asyncio.create_task(batch.execute(max_jobs=4,parallelism=1,run_factory=Controlled))
        await entered.wait()
        result=batch.delete_test('A')
        assert result['deleted_runs']==0 and not batch.stopping('B')
        release.set();state=await task
        assert len(state['jobs'])==2 and all(j['test_id']=='B' and j['status']=='completed' for j in state['jobs'])
        assert state['status']=='completed'
        assert [t['id'] for t in batch.read()['planner_spec']['tests']]==['B']
    asyncio.run(check())


def test_delete_moves_only_selected_runs_to_trash_and_last_test_can_be_deleted(tmp_path):
    store=Store(tmp_path);batch=Batch.create(store,plan())
    for test_id,rid in [('A','a'*32),('B','b'*32)]:
        store.update({'id':rid,'batch_id':batch.id,'test_id':test_id,'status':'stopped','tick':3})
        store.write_json(store.path(rid)/'marker.json',{'keep':test_id})
    before=copy.deepcopy(batch.read()['jobs'][2:])
    batch.delete_test('A')
    assert store.get('b'*32)['status']=='stopped' and batch.read()['jobs']==before
    with pytest.raises(KeyError):store.get('a'*32)
    assert (store.root/'trash/runs'/('a'*32)/'marker.json').is_file()
    batch.delete_test('B')
    assert batch.read()['status']=='deleted' and batch.read()['jobs']==[]


def test_api_rejects_unscoped_planner_start_and_supports_scoped_stop_delete(tmp_path):
    store=Store(tmp_path);batch=Batch.create(store,plan())
    async def check():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(tmp_path)),base_url='http://test') as client:
            response=await client.post('/api/batches/'+batch.id+'/execute',json={'confirm_execution':True})
            assert response.status_code==409 and 'Choose one test' in response.text
            assert all(not j['attempts'] for j in batch.read()['jobs'])
            response=await client.post('/api/batches/'+batch.id+'/stop?test_id=A')
            assert response.status_code==200 and batch.stopping('A') and not batch.stopping('B')
            response=await client.delete('/api/batches/'+batch.id+'/tests/A')
            assert response.status_code==200 and len(batch.read()['jobs'])==2
            response=await client.delete('/api/batches/'+batch.id+'/tests/B')
            assert response.status_code==200
            assert (await client.get('/api/batches')).json()==[]
    asyncio.run(check())
