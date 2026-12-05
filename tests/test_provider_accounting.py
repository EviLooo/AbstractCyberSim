"""Mocked transport only: no installed model or external provider is contacted."""
import asyncio
import json
import httpx
import pytest
from backend.app.providers import BudgetExceeded, Cognition, InvalidDecision
from backend.app.providers import ProviderRefusal, sanitize_proposal


def test_explicit_refusal_keeps_known_cost_and_has_no_repair(tmp_path, monkeypatch):
    class Response:
        def raise_for_status(self): pass
        def json(self):
            return {'message':{'refusal':'Structured fixture refusal'},'prompt_eval_count':10,'eval_count':4}
    class Client:
        def __init__(self,**kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self,*args): pass
        async def post(self,*args,**kwargs): return Response()
    monkeypatch.setattr(httpx,'AsyncClient',Client)
    cognition = Cognition(CognitionConfig(provider='ollama',model='fixture'),tmp_path/'transcript.jsonl')
    with pytest.raises(ProviderRefusal):
        asyncio.run(cognition.worker('Red_0',{}, {'action':'Sleep'}))
    assert cognition.calls==1 and cognition.used==14 and cognition.refusals==1
    assert cognition.unknown_usage==0 and cognition.actor_usage['Red_0']['repair_calls']==0
from packages.contracts.models import CognitionConfig


def test_bad_json_raises_invalid_decision_without_retry(tmp_path, monkeypatch):
    """Bad JSON from provider is NOT retried — raises InvalidDecision immediately."""
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"model": "fixture", "message": {"content": "{bad JSON"}, "prompt_eval_count": 10, "eval_count": 4}

    class Client:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, json):
            return Response()

    monkeypatch.setattr(httpx, "AsyncClient", Client)
    cognition = Cognition(CognitionConfig(provider="ollama", model="fixture"), tmp_path / "transcript.jsonl")
    # Bad JSON → wrapped as InvalidDecision immediately (no retry).
    with pytest.raises(InvalidDecision, match="unparseable JSON"):
        asyncio.run(cognition.worker("Red_0", {"actor": "Red_0", "native": {"known": {}}}, {"action": "Sleep"}))
    assert cognition.calls == 1 and cognition.failures == 1


def test_sanitize_proposal_fixes_cross_field_violations():
    """Unit test for the sanitize_proposal function."""
    # port/probe on non-Probe action → nulled
    raw = {"action": "AttemptAccess", "port": 22, "probe": "connectivity", "method": "ssh_weak_auth", "token_ref": None, "basis_evidence_ids": []}
    result = sanitize_proposal(raw)
    assert result["port"] is None and result["probe"] is None
    assert result["method"] == "ssh_weak_auth"

    # method on non-AttemptAccess → nulled
    raw2 = {"action": "Probe", "port": 22, "probe": "auth_policy", "method": "ssh_weak_auth", "token_ref": "tok-123", "basis_evidence_ids": []}
    result2 = sanitize_proposal(raw2)
    assert result2["method"] is None and result2["token_ref"] is None
    assert result2["port"] == 22 and result2["probe"] == "auth_policy"

    # token_ref on non-credential_login → nulled
    raw3 = {"action": "AttemptAccess", "method": "web_rfi", "token_ref": "tok-abc", "basis_evidence_ids": []}
    result3 = sanitize_proposal(raw3)
    assert result3["token_ref"] is None

    # basis_evidence_ids filtered
    raw4 = {"action": "Sleep", "basis_evidence_ids": ["Red_0:1:1", "note-abc", "tok-xyz", "Red_0:2:3"]}
    result4 = sanitize_proposal(raw4, eligible_evidence_ids={"Red_0:1:1", "Red_0:2:3"})
    assert result4["basis_evidence_ids"] == ["Red_0:1:1", "Red_0:2:3"]

    # Non-dict passthrough
    assert sanitize_proposal("not a dict") == "not a dict"

    # No eligible_evidence_ids → no filtering
    raw5 = {"action": "Sleep", "basis_evidence_ids": ["note-abc"]}
    result5 = sanitize_proposal(raw5, eligible_evidence_ids=None)
    assert result5["basis_evidence_ids"] == ["note-abc"]


def test_sanitize_fixes_openai_cross_field_then_validates(tmp_path, monkeypatch):
    """OpenAI returns port=22 on AttemptAccess → sanitize nulls it → validates OK."""
    dirty_response = json.dumps({
        "action": "AttemptAccess", "session": 0, "target": "10.0.20.162",
        "rationale": "Try SSH", "method": "ssh_weak_auth",
        "probe": "auth_policy", "port": 22,  # WRONG: Probe-only fields on AttemptAccess
        "token_ref": None, "source_host": None, "basis_evidence_ids": ["note-abc123"]
    })

    class Response:
        def raise_for_status(self): pass
        def json(self):
            return {
                "status": "completed",
                "model": "gpt-4.1-mini",
                "usage": {"input_tokens": 50, "output_tokens": 15},
                "output": [{"type": "message", "content": [{"type": "output_text", "text": dirty_response}]}],
            }

    class Client:
        def __init__(self, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def post(self, url, headers=None, json=None): return Response()

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(httpx, "AsyncClient", Client)
    cognition = Cognition(CognitionConfig(provider="openai", model="gpt-4.1-mini"), tmp_path / "sanitize.jsonl")
    # Pass eligible evidence so note-abc123 gets filtered out
    view = {"actor": "Red_0", "research_evidence": [{"evidence_id": "Red_0:2:2"}], "evidence_ids": []}
    result = asyncio.run(cognition.worker("Red_0", view, {"action": "Sleep"}))
    assert result["action"] == "AttemptAccess"
    assert result["port"] is None and result["probe"] is None
    assert result["basis_evidence_ids"] == []  # note-abc123 was filtered out
    assert cognition.calls == 1  # no retry call


def test_insufficient_budget_makes_no_call(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Transport must not be contacted")
    monkeypatch.setattr(httpx, "AsyncClient", forbidden)
    cognition = Cognition(CognitionConfig(provider="ollama", model="fixture", max_team_tokens=1000), tmp_path / "transcript.jsonl")
    with pytest.raises(BudgetExceeded):
        asyncio.run(cognition.worker("Red_0", {}, {"action": "Sleep"}))
    assert cognition.calls == 0


def test_unknown_usage_after_transport_error_is_never_recorded_as_free(tmp_path, monkeypatch):
    class Client:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, *args, **kwargs):
            raise httpx.ConnectError("fixture transport failure")

    monkeypatch.setattr(httpx, "AsyncClient", Client)
    cognition = Cognition(CognitionConfig(provider="ollama", model="fixture"), tmp_path / "transcript.jsonl")
    with pytest.raises(httpx.ConnectError):
        asyncio.run(cognition.worker("Red_0", {}, {"action": "Sleep"}))
    assert cognition.used > 0 and cognition.unknown_usage == 1
    assert cognition.calls == 1 and cognition.failures == 1
    record = json.loads(cognition.path.read_text())
    assert record["usage_status"] == "unknown_reserved"


def test_cancelled_inflight_provider_keeps_unknown_cost_and_actor_ledger(tmp_path, monkeypatch):
    entered = None
    class Client:
        def __init__(self, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            pass
        async def post(self, *args, **kwargs):
            entered.set()
            await asyncio.Event().wait()
    monkeypatch.setattr(httpx, 'AsyncClient', Client)
    cognition = Cognition(CognitionConfig(provider='ollama', model='mock-only'), tmp_path/'cancelled.jsonl')
    async def check():
        nonlocal entered
        entered = asyncio.Event()
        task = asyncio.create_task(cognition.worker('Red_0', {}, {'action':'Sleep'}))
        await entered.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    asyncio.run(check())
    record = json.loads(cognition.path.read_text(encoding='utf-8'))
    assert record['error']=='cancelled_unknown_outcome'
    assert cognition.used==record['reserved_tokens'] and cognition.unknown_usage==1
    assert cognition.summary()['per_actor_usage']['Red_0']['charged_tokens']==cognition.used


def test_openai_worker_coordinator_strict_schema_and_usage(tmp_path, monkeypatch):
    requests = []
    replies = [
        {
            "id": "resp_1",
            "model": "gpt-4.1-mini-2025-04-14",
            "status": "completed",
            "usage": {"input_tokens": 100, "output_tokens": 25},
            "output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps({"action": "Sleep", "session": 0, "target": None, "rationale": "Wait", "method": None, "probe": None, "port": None, "token_ref": None, "source_host": None, "basis_evidence_ids": []})}]}],
        },
        {
            "id": "resp_2",
            "model": "gpt-4.1-mini-2025-04-14",
            "status": "completed",
            "usage": {"input_tokens": 80, "output_tokens": 20},
            "output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps({"Red_0": {"action": "DiscoverRemoteSystems", "session": 0, "target": "10.0.0.0/24", "rationale": "Scan subnet", "method": None, "probe": None, "port": None, "token_ref": None, "source_host": None, "basis_evidence_ids": ["e0"]}, "Red_1": None})}]}],
        },
    ]

    class Response:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            pass

        def json(self):
            return self._payload

    class Client:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, headers=None, json=None):
            requests.append((url, headers, json))
            return Response(replies.pop(0))

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-key")
    monkeypatch.setattr(httpx, "AsyncClient", Client)
    cognition = Cognition(CognitionConfig(provider="openai", model="gpt-4.1-mini"), tmp_path / "openai.jsonl")

    worker_result = asyncio.run(cognition.worker("Red_0", {"actor": "Red_0"}, {"action": "Sleep"}))
    assert worker_result["action"] == "Sleep"

    coord_view = {"role": "coordinator", "tick": 1, "workers": ["Red_0", "Red_1"], "delivered_reports": [{"sender": "Red_0", "evidence_ids": ["e0"]}]}
    coord_result = asyncio.run(cognition.coordinator(coord_view, {"Red_0": {"proposal": {"action": "Sleep"}}, "Red_1": {"proposal": {"action": "Sleep"}}}))
    assert set(coord_result) == {"Red_0"}
    assert coord_result["Red_0"]["proposal"]["action"] == "DiscoverRemoteSystems"
    assert coord_result["Red_0"]["evidence_ids"] == ["e0"]

    assert cognition.calls == 2 and cognition.used == 225 and cognition.unknown_usage == 0
    url, headers, worker_req = requests[0]
    assert url == "https://api.openai.com/v1/responses"
    assert headers == {"Authorization": "Bearer sk-test-key"}
    assert worker_req["temperature"] == 0
    worker_schema = worker_req["text"]["format"]["schema"]
    assert worker_schema["additionalProperties"] is False
    assert set(worker_schema["required"]) == set(worker_schema["properties"])
    assert "minimum" not in worker_schema["properties"]["session"]
    assert "maxLength" not in worker_schema["properties"]["rationale"]
    coord_schema = requests[1][2]["text"]["format"]["schema"]
    assert coord_schema["required"] == ["Red_0", "Red_1"]


def test_openai_missing_key_refusal_and_incomplete_handling(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    cognition = Cognition(CognitionConfig(provider="openai", model="gpt-4.1-mini"), tmp_path / "missing.jsonl")
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        asyncio.run(cognition.worker("Red_0", {}, {"action": "Sleep"}))
    assert cognition.calls == 0 and cognition.used == 0

    responses = [
        {"status": "completed", "usage": {"input_tokens": 30, "output_tokens": 10}, "output": [{"type": "message", "content": [{"type": "refusal", "refusal": "Policy refusal"}]}]},
        {"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}, "usage": {"input_tokens": 20, "output_tokens": 50}, "output": []},
    ]

    class Response:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            pass

        def json(self):
            return self._payload

    class Client:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, headers=None, json=None):
            return Response(responses.pop(0))

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-key")
    monkeypatch.setattr(httpx, "AsyncClient", Client)
    cognition = Cognition(CognitionConfig(provider="openai", model="o3-mini"), tmp_path / "outcomes.jsonl")
    with pytest.raises(ProviderRefusal, match="Policy refusal"):
        asyncio.run(cognition.worker("Red_0", {}, {"action": "Sleep"}))
    assert cognition.used == 40 and cognition.refusals == 1 and cognition.unknown_usage == 0

    with pytest.raises(RuntimeError, match="max_output_tokens"):
        asyncio.run(cognition.worker("Red_0", {}, {"action": "Sleep"}))
    assert cognition.used == 110 and cognition.unknown_usage == 0
