"""Swarm service-flow checks with fake HTTP AND engine; never live qualification.

Run, Cognition, PrivateMemory, MessageBus and Organization remain real. The fake
engine is a protocol fixture, not a replacement test of native CC4 admission.
"""
import asyncio
import copy
import json
import subprocess

import httpx
import pytest

from backend.app import runs
from backend.app.storage import Store
from packages.contracts.models import ActionProposal, EpisodeConfig
from packages.contracts.research_catalog import PUBLIC_CATALOG
from tests.research.helpers import config


class SimulatedEngine:
    """Minimal actor-local protocol fixture; no process or CybORG is started."""

    def __init__(self, *args):
        self.process = None
        self.closed = False
        self.tick = 0
        self.steps = []
        self.ingests = []
        self.registry = {}
        self.actors = ["Red_0", "Red_1"]
        self.views = {}
        for actor in self.actors:
            self.views[actor] = {
                "actor": actor,
                "sessions": [{"id": 0, "hostname": "owned", "active": True,
                              "controller": True, "privileged": False}],
                "known": {"hostname": ["owned"], "subnet": [],
                          "ip_address": ["10.0.0.1", "10.0.0.2"]},
                "scan_cache": {"0": {"10.0.0.2": [80]}},
                "pending_action": None, "possessed_tokens": [],
                "catalog": copy.deepcopy(PUBLIC_CATALOG),
            }

    async def start(self):
        return {"execution_mode": "MOCK_ENGINE_NOT_CC4"}

    def frame(self, actions):
        observations = {}
        for actor in self.actors:
            fields = {"System info": {"Hostname": "owned"},
                      "Interface": [{"IP Address": "10.0.0.1"}]}
            if actor == "Red_0" and self.tick == 0:
                fields["Research evidence"] = [{"kind": "artifact",
                    "text": "PRIVATE_FIXTURE_NOTE", "lead": {
                        "hostname": "peer-lead", "address": "10.0.0.99"}}]
            if self.tick and any(a["actor"] == actor and a["proposal"]["action"] != "Sleep"
                                 for a in actions):
                fields["Research evidence"] = [{"kind": "artifact",
                                               "text": "MOCK_EXECUTION_FOLLOWUP"}]
            delta = {"actor": actor, "tick": self.tick,
                     "evidence_id": f"{actor}:{self.tick}:fixture", "data": {"owned": fields}}
            observations[actor] = delta
            self.registry[delta["evidence_id"]] = copy.deepcopy(delta)
        return {"actors": self.actors, "tick": self.tick, "native_step_count": self.tick,
                "world": {"world_id": "MOCK_WORLD_NOT_NATIVE"},
                "truth": {"research_truth": "NEVER_IN_AGENT_INPUT"},
                "observations": observations, "views": copy.deepcopy(self.views),
                "actions": actions, "score": {"mission_success": False},
                "native_done": False, "engine_profile": "enterprise_cc4_research",
                "execution_trace": [{"actor": a["actor"], "phase": "joint",
                    "action": a["proposal"]["action"], "outcome": a["outcome"]}
                    for a in actions]}

    async def call(self, method, **params):
        if method == "create":
            assert params["config"]["team"]["workers"] == 2
            assert params["config"]["team"]["architecture"] == "swarm"
            return self.frame([])
        if method == "qualify":
            return {"status": "mock_only_not_native_qualified"}
        if method == "ingest_intel":
            self.ingests.append(copy.deepcopy(params))
            accepted, evidence, fragment = [], [], {}
            for eid in params["evidence_ids"]:
                delta = self.registry.get(eid)
                if delta and delta["actor"] == params["sender"]:
                    accepted.append(eid)
                    evidence.append(copy.deepcopy(delta))
                    fragment.update(copy.deepcopy(delta["data"]))
            # Deliberately grant no session, privilege, or sender scan cache.
            return {"view": copy.deepcopy(self.views[params["recipient"]]),
                    "accepted_evidence": accepted, "evidence": evidence,
                    "address_fragment": fragment}
        assert method == "step"
        self.steps.append(copy.deepcopy(params["proposals"]))
        self.tick += 1
        actions = []
        for actor, proposal in params["proposals"].items():
            proposal = ActionProposal.model_validate(proposal).model_dump()
            active = proposal["action"] != "Sleep"
            actions.append({"actor": actor, "proposal": proposal, "valid": True,
                "submitted": active, "started_tick": self.tick, "remaining_ticks": 0,
                "duration": 1, "lifecycle": "completed", "outcome": "TRUE" if active else "UNKNOWN",
                "native_action": proposal["action"], "state_delta": {}})
        return self.frame(actions)

    async def close(self):
        self.closed = True


@pytest.fixture
def swarm(tmp_path, monkeypatch):
    from tests.research.token_counting_fakes import mock_counter
    mock_counter(monkeypatch)
    requests = []
    state = {"choose": lambda view: {"action": "Sleep"}}

    def forbidden(*args, **kwargs):
        pytest.fail("No network or engine process is authorized by this test")

    class Client:
        def __init__(self, **kwargs):
            assert kwargs["timeout"] == 180

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, **kwargs):
            request = copy.deepcopy(kwargs["json"])
            view = json.loads(request["messages"][1]["content"])
            assert "role" not in view and view["actor"] in ("Red_0", "Red_1")
            requests.append(request)
            decision = state["choose"](view)
            if asyncio.iscoroutine(decision):
                decision = await decision
            return httpx.Response(200, request=httpx.Request("POST", url), json={
                "model": "MOCK_RESPONSE_NOT_LIVE_QWEN", "done_reason": "stop",
                "message": {"content": json.dumps(decision)},
                "prompt_eval_count": 10, "eval_count": 4})

    monkeypatch.setattr(runs, "EngineBridge", SimulatedEngine)
    monkeypatch.setattr(httpx, "AsyncClient", Client)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", forbidden)
    data = config(workers=2, architecture="swarm")
    data["cognition"].update(provider="ollama", scripted_policy="legacy", model="qwen3.5:4b", temperature=0,
        timeout_seconds=180, ollama_num_ctx=24576, max_team_tokens=60000)
    data["schedule"]["max_ticks"] = 8
    data["communication"]["extra_delay"] = 2
    run = runs.Run(EpisodeConfig.model_validate(data), Store(tmp_path))
    # Explicit provenance: configured provider=is_llm is NOT proof of live HTTP.
    run.store.write_json(run.directory / "mock-verification.json", {
        "execution_mode": "mock_http_and_mock_engine", "live_qualification": False})
    return run, requests, state


def inputs(requests):
    return [json.loads(r["messages"][1]["content"]) for r in requests]


def choose_action(view, action):
    return next(p for p in view["eligible_candidates"] if p["action"] == action)


def test_two_workers_no_coordinator_and_saved_mock_execution(swarm):
    run, requests, state = swarm
    state["choose"] = lambda view: choose_action(view, "InspectArtifacts")

    async def check():
        try:
            await run.initialize()
            await run.advance()
            assert run.actors == run.bus.reasoners == ["Red_0", "Red_1"]
            assert set(run.cognition.actor_usage) == set(run.actors)
            assert run.cognition.calls == 2 and run.cognition.used == 28
            frame = run.store.frame(run.id, 1)
            assert frame["coordinator"] is None
            assert all(m["kind"] == "claim" and m["status"] == "pending"
                       and m["recipient"] != "Coordinator" for m in frame["messages"])
            assert all(a["proposal"]["action"] == "InspectArtifacts" for a in frame["actions"])
            assert all(frame["private_views"][a]["research_evidence"] for a in run.actors)
            transcript = [json.loads(s) for s in run.cognition.path.read_text().splitlines()]
            assert all(r["role"] == "worker" and r["response"]["model"].startswith("MOCK_")
                       for r in transcript)
            assert not json.loads((run.directory / "mock-verification.json").read_text())["live_qualification"]
            assert json.loads((run.directory / "qualification.json").read_text())["status"].startswith("mock_only")
            for request in requests:
                assert request["think"] is False and request["truncate"] is False
                assert request["shift"] is False and request["options"] == {
                    "temperature": 0, "num_predict": 512, "num_ctx": 24576}
                assert "NEVER_IN_AGENT_INPUT" not in json.dumps(request)
                view = json.loads(request["messages"][1]["content"])
                assert run.engine.steps[0][view["actor"]] == ActionProposal.model_validate(
                    choose_action(view, "InspectArtifacts")).model_dump()
            assert "PRIVATE_FIXTURE_NOTE" in json.dumps(inputs(requests)[0])
            assert "PRIVATE_FIXTURE_NOTE" not in json.dumps(inputs(requests)[1])
        finally:
            await run.stop()
        assert run.engine.closed
    asyncio.run(asyncio.wait_for(check(), 5))


def test_claim_and_evidence_are_private_until_actual_delayed_delivery(swarm):
    run, requests, _ = swarm

    async def check():
        try:
            await run.initialize()
            original = copy.deepcopy(run.memory["Red_1"].view)
            for tick in (1, 2, 3):
                await run.advance()
                recipient = inputs(requests)[-1]
                assert recipient["inbox"] == [] and "PRIVATE_FIXTURE_NOTE" not in json.dumps(recipient)
                assert run.frames[-1]["delivery_events"] == []
            await run.advance()
            recipient = inputs(requests)[-1]
            assert "PRIVATE_FIXTURE_NOTE" in json.dumps(recipient)
            assert all(m["status"] == "delivered" and m["created_tick"] == 1
                       and m["resolved_tick"] == 4 for m in recipient["inbox"])
            assert all(r["origin"] == "Red_0" and r["observed_tick"] == 0
                       and r["received_tick"] == 4 for r in recipient["research_evidence"])
            assert recipient["native"]["sessions"] == original["sessions"]
            assert recipient["native"]["scan_cache"] == original["scan_cache"]
            assert run.engine.ingests
            events = [json.loads(s) for s in (run.directory / "events.jsonl").read_text().splitlines()]
            assert any(e["type"] == "intel_delivery" for e in events)
        finally:
            await run.stop()
    asyncio.run(asyncio.wait_for(check(), 5))


def test_forged_or_not_yet_observed_evidence_is_not_ingested(swarm):
    run, _, _ = swarm

    async def check():
        try:
            await run.initialize()
            # A real ID in the simulated registry is insufficient if its sender
            # has not yet received the observation through its private channel.
            run.engine.registry["Red_0:0:unobserved"] = {"actor": "Red_0"}
            run.bus.enqueue("Red_0", ["Red_1"], "claim", {"proposal": {"action": "Sleep"}},
                ["Red_1:invented", "Red_0:0:unobserved"], 0)
            deliveries, _ = run.bus.deliver(3)
            await run.bridge_messages(deliveries)
            assert not run.engine.ingests
            assert not run.memory["Red_1"].accepted_peer_evidence
            events = [json.loads(s) for s in (run.directory / "events.jsonl").read_text().splitlines()]
            assert sum(e["type"] == "intel_rejected" for e in events) == 2
        finally:
            await run.stop()
    asyncio.run(asyncio.wait_for(check(), 5))


def test_conflicting_access_intents_wait_for_delivery_then_local_tie_break(swarm):
    run, _, state = swarm
    state["choose"] = lambda view: next(p for p in view["eligible_candidates"]
        if p["action"] == "AttemptAccess" and p["method"] == "web_rfi")

    async def check():
        try:
            await run.initialize()
            for _ in range(3):
                await run.advance()
                assert all(p["action"] == "Sleep" for p in run.engine.steps[-1].values())
                assert all(m["payload"]["proposal"]["action"] == "AttemptAccess"
                           for m in run.bus.messages)
            await run.advance()
            assert run.engine.steps[-1]["Red_0"]["action"] == "AttemptAccess"
            assert run.engine.steps[-1]["Red_1"]["action"] == "Sleep"
            assert "peer claim" in run.engine.steps[-1]["Red_1"]["rationale"]
        finally:
            await run.stop()
    asyncio.run(asyncio.wait_for(check(), 5))


@pytest.mark.parametrize("invalid", ["unknown_target", "missing_citation", "unpossessed_token"])
def test_private_admission_rejects_unavailable_information_before_engine(swarm, invalid):
    run, _, state = swarm

    def choose(view):
        if view["actor"] == "Red_0":
            return {"action": "Sleep"}
        proposal = choose_action(view, "DiscoverNetworkServices")
        if invalid == "unknown_target":
            proposal["target"] = "10.0.0.250"
        elif invalid == "missing_citation":
            proposal["basis_evidence_ids"] = ["Red_0:unavailable"]
        else:
            proposal.update(action="AttemptAccess", method="credential_login", token_ref="unowned")
        return proposal

    state["choose"] = choose

    async def check():
        try:
            await run.initialize()
            await run.advance()
            assert run.engine.steps[-1]["Red_1"]["action"] == "Sleep"
            rejected = next(a for a in run.frames[-1]["actions"] if a["actor"] == "Red_1")
            assert not rejected["valid"] and "not been delivered" in rejected["rejection"]
        finally:
            await run.stop()
    asyncio.run(asyncio.wait_for(check(), 5))


def test_invalid_model_action_gets_one_repair_and_never_reaches_engine(swarm):
    run, requests, state = swarm
    state["choose"] = lambda view: {"action": "INVENTED_ACTION"}

    async def check():
        try:
            await run.initialize()
            await run.advance()
            assert run.meta["termination_reason"] == "invalid_decision"
            assert run.meta["error_type"] == "InvalidDecision"
            assert len(requests) == run.cognition.calls == 2
            assert run.cognition.actor_usage["Red_0"]["repair_calls"] == 1
            assert not run.engine.steps and run.engine.closed
        finally:
            await run.stop()
    asyncio.run(asyncio.wait_for(check(), 5))


def test_cancelled_mock_provider_closes_engine_and_saves_unknown_accounting(swarm):
    run, requests, state = swarm

    async def check():
        entered = asyncio.Event()

        async def blocked(view):
            entered.set()
            await asyncio.Event().wait()

        state["choose"] = blocked
        try:
            await run.initialize()
            task = asyncio.create_task(run.advance())
            await asyncio.wait_for(entered.wait(), 1)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(task, 1)
            assert run.engine.closed and not run.engine.steps
            assert run.meta["termination_reason"] == "cancelled"
            assert len(requests) == run.cognition.calls == run.cognition.unknown_usage == 1
            transcript = json.loads(run.cognition.path.read_text())
            assert transcript["usage_status"] == "unknown_reserved"
        finally:
            await run.stop()
    asyncio.run(asyncio.wait_for(check(), 5))
