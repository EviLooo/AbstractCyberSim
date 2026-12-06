"""Offline contract tests for compact model context and adapter entry points."""
import asyncio
import copy
import json

import httpx
import pytest

from backend.app.context import INSTRUCTIONS, expand_context, prepare_context, serialize
from backend.app.providers import Cognition
from packages.contracts.models import CognitionConfig


def private_view(actor="Red_0", recipe="investigate"):
    observation = {"host": "simulated_host", "field": "observed_fact",
                   "value": "A" * 200, "evidence_id": actor + ":0:0",
                   "origin": actor, "source": "self_observed",
                   "observed_tick": 0, "received_tick": 1}
    return {"actor": actor, "mission": {"recipe": recipe},
            "hosts": {"simulated_host": observation},
            "beliefs": {"records": [dict(observation, age=1, stale=False)],
                        "history": [observation] * 8},
            "history": [{"tick": i, "outcome": "unknown", "evidence": observation}
                        for i in range(12)],
            "inbox": [], "suggested_action": {"action": "Sleep"}}


@pytest.mark.parametrize("recipe", ["linear_control", "investigate", "combine", "recover"])
@pytest.mark.parametrize("workers", [1, 2, 4])
@pytest.mark.parametrize("architecture", ["independent", "swarm", "hierarchy"])
def test_round_trip_and_visibility(recipe, workers, architecture):
    views = [private_view(f"Red_{i}", recipe) for i in range(workers)]
    for view in views:
        before = copy.deepcopy(view)
        encoded, instructions, audit = prepare_context(view)
        assert expand_context(encoded) == before
        assert view == before
        assert audit["saved_bytes"] > 0
        assert instructions == INSTRUCTIONS
        for other in views:
            if other["actor"] != view["actor"]:
                assert other["actor"] not in serialize(encoded)
    if architecture == "hierarchy":
        # Coordinator receives only the report supplied to it, never other memory.
        coordinator = {"workers": [v["actor"] for v in views],
                       "delivered_reports": [views[0]], "tick": 2}
        encoded, _, _ = prepare_context(coordinator)
        assert expand_context(encoded) == coordinator


def test_distinct_provenance_and_timing_survive():
    view = private_view()
    record = view["beliefs"]["records"][0]
    view["beliefs"]["records"].extend([
        dict(record, source="peer_report", received_tick=2),
        dict(record, value="changed", observed_tick=3, stale=True)])
    encoded, _, _ = prepare_context(view)
    assert expand_context(encoded) == view


def test_collision_small_inputs_raw_and_unicode():
    for view in [{}, {"text": "مرحبا"}, {"$ref": "literal host data"},
                 {"nested": [{"$columns": ["literal"]}]}]:
        encoded, instructions, audit = prepare_context(view)
        assert encoded == view
        assert instructions == ""
        assert not audit["applied"]
    view = private_view()
    assert prepare_context(view, "raw")[0] == view
    with pytest.raises(ValueError):
        prepare_context(view, "unsupported")


@pytest.mark.parametrize("provider", ["ollama", "openai"])
@pytest.mark.parametrize("role", ["worker", "coordinator"])
def test_normal_provider_entry_points(tmp_path, monkeypatch, provider, role):
    captured = []
    view = private_view()
    supplied = view if role == "worker" else {
        "workers": ["Red_0"], "delivered_reports": [
            {"evidence_ids": [], "research_evidence": [], "payload": view}]}
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            answer = {"action": "Sleep"} if role == "worker" else {"Red_0": None}
            text = json.dumps(answer)
            if provider == "openai":
                return {"status": "completed", "output": [
                    {"type": "message", "content": [
                        {"type": "output_text", "text": text}]}],
                        "usage": {"input_tokens": 20, "output_tokens": 5}}
            return {"message": {"content": text},
                    "prompt_eval_count": 20, "eval_count": 5}

    class Client:
        def __init__(self, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            pass
        async def post(self, url, **kwargs):
            captured.append(kwargs["json"])
            return Response()

    monkeypatch.setattr(httpx, "AsyncClient", Client)
    monkeypatch.setenv("OPENAI_API_KEY", "fixture")
    cognition = Cognition(CognitionConfig(provider=provider, model="fixture"),
                          tmp_path / "transcript.jsonl")
    if role == "worker":
        asyncio.run(cognition.worker("Red_0", view, {"action": "Sleep"}))
    else:
        asyncio.run(cognition.coordinator(supplied, {}))
    payload = captured[0]
    content = payload["input"] if provider == "openai" else payload["messages"][1]["content"]
    from backend.app.providers import WorkingContext
    assert expand_context(json.loads(content)) == WorkingContext(supplied).view
    transcript = json.loads(cognition.path.read_text().splitlines()[0])
    assert transcript["context_encoding"]["applied"]
    assert transcript["charged_tokens"] == 25
