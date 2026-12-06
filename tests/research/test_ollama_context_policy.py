"""Complete-context policy with mocked HTTP only; no model or engine runs."""
import asyncio
import copy
import json

import httpx
import pytest

from backend.app.providers import Cognition, ContextExceeded, InvalidDecision, BudgetExceeded
from packages.contracts.models import CognitionConfig
from tools.run_hierarchy_llm_pilot import PilotCognition, pilot_config, PILOT_NUM_CTX


def transport(monkeypatch, responses):
    from tests.research.token_counting_fakes import mock_counter
    mock_counter(monkeypatch)
    captured = []
    replies = iter(responses)

    class Client:
        def __init__(self, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            pass
        async def post(self, url, **kwargs):
            captured.append(copy.deepcopy(kwargs['json']))
            reply = next(replies)
            if isinstance(reply, tuple):
                return httpx.Response(reply[0], json={'error': reply[1]}, request=httpx.Request('POST', url))
            return httpx.Response(200, json={'message':{'content':reply},
                'prompt_eval_count':10,'eval_count':4}, request=httpx.Request('POST', url))

    monkeypatch.setattr(httpx, 'AsyncClient', Client)
    return captured


@pytest.mark.parametrize('role', ['worker','coordinator'])
def test_explicit_context_preserves_full_inputs_and_validated_identity(tmp_path, monkeypatch, role):
    proposal = {'action':'InspectArtifacts','session':0,'target':'owned','source_host':'owned',
                'basis_evidence_ids':['Red_0:0:0']}
    view = {'workers':['Red_0'],'catalog':{'version':'minimal_access_v1'},
        'delivered_reports':[{'sender':'Red_0','evidence_ids':['Red_0:0:0'],
                             'payload':{'candidates':[proposal]}}],
        'private_observation':{'notes':['keep this evidence exactly']}}
    original = copy.deepcopy(view)
    captured = transport(monkeypatch, [json.dumps(proposal if role=='worker' else {'Red_0':proposal})])
    cognition = PilotCognition(pilot_config().cognition, tmp_path/'context.jsonl')
    if role == 'worker':
        result = asyncio.run(cognition.worker('Red_0',view,{'action':'Sleep'}))
    else:
        result = asyncio.run(cognition.coordinator(view,{}))['Red_0']['proposal']
    assert result['source_host'] == 'owned' and result['basis_evidence_ids'] == ['Red_0:0:0']
    request = captured[0]
    assert request['options'] == {'temperature':0,'num_predict':512,'num_ctx':24576}
    assert request['truncate'] is False and request['shift'] is False and request['think'] is False
    supplied = json.loads(request['messages'][1]['content'])
    if role == 'worker':
        supplied.pop('suggested_action')
    assert supplied == original == view
    row = json.loads(cognition.path.read_text())
    assert row['request'] == request and row['context_policy']['num_ctx'] == PILOT_NUM_CTX
    assert row['context_policy']['output_headroom'] == 512
    assert cognition.calls == 1 and cognition.used == 14


@pytest.mark.parametrize('role', ['worker','coordinator'])
def test_oversized_complete_request_fails_locally_without_dispatch(tmp_path, monkeypatch, role):
    captured = transport(monkeypatch, [])
    cognition = PilotCognition(pilot_config().cognition,tmp_path/'overflow.jsonl')
    view = {'workers':['Red_0'],'delivered_reports':[], 'private_observation':'x'*25000}
    with pytest.raises(ContextExceeded, match='no provider request dispatched'):
        if role == 'worker':
            asyncio.run(cognition.worker('Red_0',view,{'action':'Sleep'}))
        else:
            asyncio.run(cognition.coordinator(view,{}))
    assert captured == [] and cognition.calls == cognition.used == 0
    record = json.loads(cognition.path.read_text())
    assert record['dispatched'] is False and record['input']['private_observation'] == view['private_observation']


def test_schema_and_output_space_are_included_in_local_guard(tmp_path, monkeypatch):
    captured = transport(monkeypatch, [])
    cognition = PilotCognition(pilot_config().cognition,tmp_path/'schema.jsonl')
    with pytest.raises(ContextExceeded):
        asyncio.run(cognition.complete('worker','Red_0',{},
            {'type':'object','description':'large schema '*2500},{'action':'Sleep'}))
    assert not captured and cognition.calls == 0


def test_repair_uses_identical_context_and_stays_accounted(tmp_path, monkeypatch):
    captured = transport(monkeypatch,['bad JSON','{"action":"Sleep"}'])
    cognition = PilotCognition(pilot_config().cognition,tmp_path/'repair.jsonl')
    assert asyncio.run(cognition.worker('Red_0',{}, {'action':'Sleep'}))['action']=='Sleep'
    assert cognition.calls == 2 and cognition.used == 28
    assert all(r['options']['num_ctx']==PILOT_NUM_CTX and r['truncate'] is False for r in captured)
    assert 'format_repair' in json.loads(captured[1]['messages'][1]['content'])


def test_explicit_context_keeps_missing_source_rejection(tmp_path, monkeypatch):
    transport(monkeypatch,['{"Red_0":{"action":"InspectArtifacts","target":"owned"}}'])
    cognition = PilotCognition(pilot_config().cognition,tmp_path/'identity.jsonl')
    with pytest.raises(InvalidDecision,match='missing source_host'):
        asyncio.run(cognition.coordinator({'workers':['Red_0'],'catalog':{'version':'minimal_access_v1'},
                                           'delivered_reports':[]},{}))
    assert cognition.calls == 1


@pytest.mark.parametrize('error', ['the input length exceeds the context length',
    'the prompt is longer than the context length currently available to the model'])
def test_server_context_rejection_is_explicit_and_not_retried(tmp_path, monkeypatch, error):
    captured = transport(monkeypatch,[(400,error)])
    cognition = PilotCognition(pilot_config().cognition,tmp_path/'server-reject.jsonl')
    with pytest.raises(ContextExceeded, match='Ollama rejected'):
        asyncio.run(cognition.worker('Red_0',{}, {'action':'Sleep'}))
    assert len(captured)==cognition.calls==1
    assert cognition.used > 0 and cognition.unknown_usage==1  # Existing conservative accounting.
    assert json.loads(cognition.path.read_text())['context_rejection']


def test_global_default_does_not_change_historical_requests(tmp_path, monkeypatch):
    captured = transport(monkeypatch,['{"action":"Sleep"}'])
    config = CognitionConfig(provider='ollama',model='fixture')
    assert config.ollama_num_ctx is None and config.max_output_tokens==512
    cognition = Cognition(config,tmp_path/'legacy.jsonl')
    asyncio.run(cognition.worker('Red_0',{}, {'action':'Sleep'}))
    assert 'num_ctx' not in captured[0]['options']
    assert 'truncate' not in captured[0] and 'shift' not in captured[0]


def test_context_policy_preserves_team_and_http_budgets(tmp_path, monkeypatch):
    captured = transport(monkeypatch,['{"action":"Sleep"}']*12)
    config = pilot_config().cognition
    cognition = PilotCognition(config,tmp_path/'request-cap.jsonl')

    async def check():
        for _ in range(12):
            await cognition.worker('Red_0',{}, {'action':'Sleep'})
        with pytest.raises(BudgetExceeded,match='before dispatch'):
            await cognition.worker('Red_0',{}, {'action':'Sleep'})

    asyncio.run(check())
    assert len(captured)==cognition.calls==12 and cognition.used==168
    config.max_team_tokens=1000
    limited=PilotCognition(config,tmp_path/'token-cap.jsonl')
    with pytest.raises(BudgetExceeded,match='team budget'):
        asyncio.run(limited.worker('Red_0',{}, {'action':'Sleep'}))
    assert limited.calls==limited.used==0 and len(captured)==12
