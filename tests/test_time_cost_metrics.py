import asyncio
import json
from copy import deepcopy

import httpx
import pytest

from backend.app.costs import response_cost
from backend.app.providers import Cognition, InvalidDecision
from backend.app.benchmarks import summarize_batch
from packages.contracts.models import CognitionConfig, EpisodeConfig


def receipt(inp=1000, out=100):
    return {"model":"gpt-6-luna", "status":"completed", "usage":{"input_tokens":inp,"output_tokens":out,
        "input_tokens_details":{"cached_tokens":200,"cache_write_tokens":300,
        "cache_write_tokens_details":{"ttl_30m_tokens":100,"ttl_12h_tokens":200}}}}


def test_receipt_cache_buckets_and_long_context():
    assert response_cost('openai','gpt-6-luna',receipt()) == pytest.approx(.0001645)
    assert response_cost('openai','gpt-6-luna',receipt(300000)) == pytest.approx(.060104)
    assert response_cost('openai','unpriced',{'usage':{'input_tokens':2,'output_tokens':3}}) is None
    invalid=receipt();invalid['usage']['input_tokens_details']['cache_write_tokens']=500
    assert response_cost('openai','gpt-6-luna',invalid) is None


def test_failed_output_and_actor_costs_are_still_charged(tmp_path, monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY','mock-only')
    data=receipt();data['output']=[{'type':'message','content':[{'type':'output_text','text':'bad json'}]}]
    class Client:
        def __init__(self,**kw): pass
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def post(self,url,**kw):return httpx.Response(200,json=data,request=httpx.Request('POST',url))
    monkeypatch.setattr(httpx,'AsyncClient',Client)
    cognition=Cognition(CognitionConfig(provider='openai',model='gpt-6-luna'),tmp_path/'calls.jsonl')
    with pytest.raises(Exception):
        asyncio.run(cognition.complete('worker','Red_0',{}, {'type':'object','properties':{}},{}))
    summary=cognition.summary()
    assert summary['cost_usd']==pytest.approx(.0001645)
    assert summary['per_actor_usage']['Red_0']['cost_usd']==summary['cost_usd']
    assert json.loads((tmp_path/'calls.jsonl').read_text())['pricing_version']


def test_test_totals_include_all_attempts_but_time_averages_finished_only():
    cfg={'team':{'architecture':'swarm'}}
    jobs=[{'test_id':'t','organization_id':'s','config':cfg,'status':'completed',
        'attempts':[{'status':'errored','metrics':{'cost_usd':.1}},
                    {'status':'completed','metrics':{'cost_usd':.2,'execution_seconds':20,'success':True}}]},
        {'test_id':'t','organization_id':'s','config':cfg,'status':'pending',
        'attempts':[{'status':'stopped','metrics':{'cost_usd':.3}}]}]
    result=summarize_batch({'name':'fixture','jobs':jobs})
    assert result['cost_usd_total']==pytest.approx(.6)
    assert result['groups'][0]['values']['execution_seconds']==20
    jobs[0]['attempts'][0]['metrics']={}
    assert summarize_batch({'name':'fixture','jobs':jobs})['cost_usd_total'] is None


@pytest.mark.engine
@pytest.mark.parametrize('architecture',['independent','swarm','hierarchy'])
def test_scripted_tick_timing_and_checkpoint(tmp_path,monkeypatch,architecture):
    from backend.app.runs import RunManager
    from backend.app.storage import Store
    from tests.research.helpers import config
    async def no_http(*a,**kw):raise AssertionError('No paid HTTP allowed')
    monkeypatch.setattr(httpx.AsyncClient,'post',no_http)
    async def check():
        manager=RunManager(Store(tmp_path))
        try:
            meta=await manager.create(EpisodeConfig.model_validate(config(workers=2,architecture=architecture)))
            run=manager.get(meta['id'])
            await run.advance();await run.advance()
            assert run.frames[1]['timing']['last_tick_seconds']>0
            assert run.meta['metrics']['execution_seconds']>=run.frames[1]['timing']['execution_seconds']
            assert run.meta['metrics']['cost_usd']==0
            measured=run.meta['metrics']['execution_seconds']
            interrupted=manager.store.interrupt(run.id,'fixture_restart')
            assert interrupted['metrics']['execution_seconds']==measured
            await run.stop()
            meta=await manager.resume(run.id,2)
            branch=manager.get(meta['id']);before=branch.timing['execution_seconds']
            await branch.advance()
            assert branch.timing['execution_seconds']>before
            assert branch.cognition.summary()['cost_usd']==0
        finally:await manager.close()
    asyncio.run(check())


def test_unknown_request_cost_is_not_reported_as_zero(tmp_path,monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY','mock-only')
    class Client:
        def __init__(self,**kw):pass
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def post(self,*args,**kw):raise httpx.ReadTimeout('mock timeout')
    monkeypatch.setattr(httpx,'AsyncClient',Client)
    cognition=Cognition(CognitionConfig(provider='openai',model='gpt-6-luna'),tmp_path/'calls.jsonl')
    with pytest.raises(httpx.ReadTimeout):
        asyncio.run(cognition.complete('worker','Red_0',{}, {'type':'object','properties':{}},{}))
    summary=cognition.summary()
    assert summary['cost_usd'] is None
    assert summary['unknown_cost_calls']==1
    assert summary['per_actor_usage']['Red_0']['cost_usd'] is None
