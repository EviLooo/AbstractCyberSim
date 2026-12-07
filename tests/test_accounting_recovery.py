import asyncio
import json
import httpx
import pytest
from backend.app.accounting import receipt_summary
from backend.app.providers import Cognition
from backend.app.storage import Store
from packages.contracts.models import CognitionConfig


def rejected():
    return {'actor':'Red_0','role':'worker','provider':'openai','model_requested':'gpt-6-luna',
        'error_type':'HTTPStatusError','error':'429 Too Many Requests','error_detail':json.dumps({'error':{'code':'credit_balance_exhausted'}}),
        'charged_tokens':90000,'usage_status':'unknown_reserved','cost_usd':None}


def test_historical_quota_rejection_does_not_erase_valid_costs(tmp_path):
    p=tmp_path/'calls.jsonl'
    good={'actor':'Red_1','role':'worker','provider':'openai','charged_tokens':100,'cost_usd':.001}
    p.write_text(json.dumps(good)+'\n'+json.dumps(rejected())+'\n',encoding='utf-8')
    total=receipt_summary(p,2)
    assert total['charged_tokens']==100 and total['cost_usd']==.001
    assert total['unknown_usage_calls']==total['unknown_cost_calls']==0
    assert total['per_actor_usage']['Red_0']['cost_usd']==0
    assert receipt_summary(p,3) is None
    timeout=dict(rejected(),error_type='ReadTimeout',error='timeout',error_detail='')
    p.write_text(json.dumps(good)+'\n'+json.dumps(timeout)+'\n',encoding='utf-8')
    total=receipt_summary(p,2)
    assert total['cost_usd'] is None and total['cost_usd_known']==.001
    assert total['charged_tokens']==90100 and total['unknown_usage_calls']==1


def test_future_quota_rejection_keeps_zero_known_cost(tmp_path,monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY','mock-only')
    class Client:
        def __init__(self,**kw):pass
        async def __aenter__(self):return self
        async def __aexit__(self,*a):pass
        async def post(self,url,**kw):
            return httpx.Response(429,json={'error':{'code':'credit_balance_exhausted'}},request=httpx.Request('POST',url))
    monkeypatch.setattr(httpx,'AsyncClient',Client)
    c=Cognition(CognitionConfig(provider='openai',model='gpt-6-luna'),tmp_path/'calls.jsonl')
    with pytest.raises(httpx.HTTPStatusError):asyncio.run(c.complete('worker','Red_0',{}, {'type':'object','properties':{}},{}))
    result=c.summary()
    assert result['charged_tokens']==result['unknown_usage_calls']==result['unknown_cost_calls']==0
    assert result['cost_usd']==0 and c._reserved_tokens==0


def test_reconciliation_updates_existing_run_once(tmp_path):
    s=Store(tmp_path);rid='a'*32
    s.update({'id':rid,'status':'completed','tick':0,'metrics':{'provider':'openai','calls':1,'charged_tokens':90000,'cost_usd':None,'cost_usd_known':0,'unknown_usage_calls':1}})
    (s.path(rid)/'provider-transcripts.jsonl').write_text(json.dumps(rejected())+'\n',encoding='utf-8')
    s.reconcile_accounting();m=s.get(rid)
    assert m['metrics']['cost_usd']==0 and m['metrics']['charged_tokens']==0
    assert m['accounting_adjustments'][0]['previous_charged_tokens']==90000
    s.reconcile_accounting()
    assert len(s.get(rid)['accounting_adjustments'])==1
