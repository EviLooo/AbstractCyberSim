"""Bounded history retrieval uses fixture providers only."""
import asyncio
import copy
import json
import httpx
import pytest
from backend.app.providers import Cognition, WorkingContext, InvalidDecision
from backend.app.context import expand_context, prepare_context
from packages.contracts.models import CognitionConfig


def snapshot(actor="Red_0"):
    rows = [{"host": "fixture-host", "field": "status", "value": i,
             "origin": actor, "evidence_id": f"{actor}:{i}:0",
             "observed_tick": i, "received_tick": i+1, "source": "self_observed"}
            for i in range(60)]
    return {"actor": actor, "beliefs": {"history": rows, "events": [],
            "records": [dict(rows[-1], age=1, stale=False, conflict=True)]},
            "native": {"sessions": [{"id": 1, "active": True}]},
            "eligible_candidates": [{"action": "Sleep"}], "history": []}


def query(collection, **kwargs):
    return dict(collection=collection, offset=0, limit=2,
                host=None, field=None, evidence_id=None, **kwargs)


def test_window_preserves_current_state_and_exact_history():
    original = snapshot()
    before = copy.deepcopy(original)
    memory = WorkingContext(original)
    assert original == before
    assert memory.view["beliefs"]["records"] == original["beliefs"]["records"]
    assert memory.view["native"] == original["native"]
    assert memory.view["eligible_candidates"] == original["eligible_candidates"]
    restored = memory.archive["worker_belief_history"] + memory.view["beliefs"]["history"]
    assert restored == original["beliefs"]["history"]
    page = memory.read(query("worker_belief_history"))
    assert page["records"][0]["record"] == original["beliefs"]["history"][0]
    assert page["next_offset"] == 2
    with pytest.raises(InvalidDecision):
        memory.read(query("other_actor_history"))
    with pytest.raises(InvalidDecision, match="limit reached"):
        memory.read(query("worker_belief_history"))


def test_coordinator_scope_and_no_cross_request_memory():
    worker = WorkingContext(snapshot("Red_0"))
    coordinator = WorkingContext({"workers": ["Red_0", "Red_1"],
        "delivered_reports": [{"sender": "Red_1", "payload": snapshot("Red_1")}]})
    assert "Red_0:0:0" not in json.dumps(coordinator.archive)
    assert "Red_1:0:0" not in json.dumps(worker.archive)
    with pytest.raises(InvalidDecision):
        coordinator.read(query("worker_belief_history"))


@pytest.mark.parametrize("provider", ["openai", "ollama"])
@pytest.mark.parametrize("role", ["worker", "coordinator"])
def test_read_then_decide_uses_common_adapters_and_charges(tmp_path, monkeypatch, provider, role):
    calls = []
    view = snapshot()
    supplied = view if role == "worker" else {
        "workers": ["Red_0"], "delivered_reports": [
            {"payload": view, "evidence_ids": [], "research_evidence": []}]}
    class Response:
        def raise_for_status(self):
            pass
        def json(self):
            payload = calls[-1]
            wire = json.loads(payload["input"] if provider == "openai"
                              else payload["messages"][1]["content"])
            context = expand_context(wire)
            if len(calls) == 1:
                collection = context["context_memory"]["collections"][0]["id"]
                output = {"decision": None, "context_request": query(collection)}
            else:
                page = context["context_read_results"][0]
                assert page["records"][0]["record"]["observed_tick"] == 0
                decision = {"action": "Sleep"} if role == "worker" else {"Red_0": None}
                output = {"decision": decision, "context_request": None}
            text = json.dumps(output)
            if provider == "openai":
                return {"status": "completed", "output": [
                    {"type": "message", "content": [{"type": "output_text", "text": text}]}],
                    "usage": {"input_tokens": 20, "output_tokens": 5}}
            return {"message": {"content": text}, "prompt_eval_count": 20, "eval_count": 5}
    class Client:
        def __init__(self, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            pass
        async def post(self, *args, **kwargs):
            calls.append(kwargs["json"])
            return Response()
    monkeypatch.setattr(httpx, "AsyncClient", Client)
    monkeypatch.setenv("OPENAI_API_KEY", "fixture")
    cognition = Cognition(CognitionConfig(provider=provider, model="fixture"),
                          tmp_path/"transcript.jsonl")
    if role == "worker":
        result = asyncio.run(cognition.worker("Red_0", supplied, {"action": "Sleep"}))
        assert result["action"] == "Sleep"
    else:
        assert asyncio.run(cognition.coordinator(supplied, {})) == {}
    assert cognition.calls == 2 and cognition.used == 50
    assert len(cognition.path.with_name("context-reads.jsonl").read_text().splitlines()) == 1


def test_large_history_input_is_smaller():
    view = snapshot()
    view["beliefs"]["history"] *= 100
    original, _, _ = prepare_context(view)
    working = WorkingContext(view)
    encoded, _, _ = prepare_context(working.view)
    assert len(json.dumps(encoded)) < len(json.dumps(original))
    assert len(working.view["beliefs"]["history"]) == 6


def test_retrieval_loop_is_bounded(tmp_path, monkeypatch):
    calls = []
    class Response:
        def raise_for_status(self):
            pass
        def json(self):
            return {"message": {"content": json.dumps({
                "decision": None, "context_request": query("worker_belief_history")})},
                "prompt_eval_count": 10, "eval_count": 2}
    class Client:
        def __init__(self, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            pass
        async def post(self, *args, **kwargs):
            calls.append(kwargs)
            return Response()
    monkeypatch.setattr(httpx, "AsyncClient", Client)
    cognition = Cognition(CognitionConfig(provider="ollama", model="fixture"),
                          tmp_path / "transcript.jsonl")
    with pytest.raises(InvalidDecision, match="retrieval limit"):
        asyncio.run(cognition.worker("Red_0", snapshot(), {"action": "Sleep"}))
    assert len(calls) == 4
    assert cognition.used == 48


def test_history_filters_and_oversize_are_explicit():
    memory = WorkingContext(snapshot())
    request = query("worker_belief_history")
    request["evidence_id"] = "Red_0:4:0"
    page = memory.read(request)
    assert len(page["records"]) == 1
    assert page["records"][0]["record"]["observed_tick"] == 4
    view = snapshot()
    view["beliefs"]["history"][0]["value"] = "x" * 10000
    memory = WorkingContext(view)
    page = memory.read(query("worker_belief_history"))
    assert page["error"] == "Record exceeds page budget"
    assert page["records"] == []
