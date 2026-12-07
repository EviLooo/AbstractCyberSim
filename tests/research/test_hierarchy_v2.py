"""Bounded objective qualification: synthetic private observations, mocked HTTP
and simulated native boundary ONLY. No Qwen, Cloud service or CybORG process.
"""
import asyncio
import copy
import json
import pickle
from types import SimpleNamespace

import httpx
import pytest
from pydantic import ValidationError

from backend.app.bridge import EngineBridge
from backend.app.hierarchy_v2 import GoalCognition, GoalOrganization, enabled
from backend.app.knowledge import PrivateMemory
from backend.app.policies import Organization, candidates
from backend.app.providers import Cognition, InvalidDecision
from backend.app.runs import Run
from backend.app.storage import Store
from backend.app.transport import MessageBus
from packages.contracts.delegation import VERSION, DelegatedObjective, ObjectiveWorkerDecision
from packages.contracts.models import ActionProposal, EpisodeConfig
from packages.contracts.research_catalog import PUBLIC_CATALOG
from tests.research.helpers import config


@pytest.fixture(autouse=True)
def no_native_or_network(monkeypatch):
    async def forbidden(*args, **kwargs):
        raise AssertionError("No real model, metadata service or native engine is allowed")
    monkeypatch.setattr(EngineBridge, "start", forbidden)
    monkeypatch.setattr(EngineBridge, "call", forbidden)
    monkeypatch.setattr(httpx.AsyncClient, "post", forbidden)
    monkeypatch.setattr(httpx.AsyncClient, "get", forbidden)


def settings(**changes):
    data = config(workers=2, architecture="hierarchy")
    data["team"]["hierarchy_mode"] = "objective_delegation_v2"
    data["cognition"].update(provider="ollama", scripted_policy="legacy", model="mock-qwen",
                             context_mode="raw", max_team_tokens=1000000)
    data.update(changes)
    return EpisodeConfig.model_validate(data)


def native(actor):
    home = "home_" + actor[-1]
    return {"actor": actor, "sessions": [{"id": 0, "hostname": home, "active": True,
             "controller": True, "privileged": False}], "scan_cache": {"0": {}},
        "known": {"hostname": [home, "remote"], "ip_address": ["10.0.0.2"], "subnet": ["10.0.0.0/24"]},
        "catalog": copy.deepcopy(PUBLIC_CATALOG), "possessed_tokens": [], "pending_action": None,
        "access_resources": {"remaining": 12}}


def memory(actor="Red_0"):
    m = PrivateMemory(actor, SimpleNamespace(enabled=True, observation_delay=0, stale_after=8))
    home = "home_" + actor[-1]
    m.observe({"actor": actor, "evidence_id": actor + ":0:0", "tick": 0, "data": {
        home: {"System info": {"Hostname": home}, "Interface": [{"IP Address": "10.0.0.1"}]},
        "10.0.0.2": {"System info": {"Hostname": "remote"}, "Interface": [{"IP Address": "10.0.0.2"}]}}}, native(actor))
    return m


def goal(tick=2, revision=1, **changes):
    value = {"objective_id": "investigate-local", "revision": revision, "worker": "Red_0",
        "goal": "Investigate the observed area and report supported routes or blockers",
        "allowed_scope": {"targets": ["home_0", "10.0.0.2", "10.0.0.0/24"], "source_hosts": ["home_0"]},
        "supporting_evidence_ids": ["Red_0:0:0"], "assigned_tick": tick,
        "expires_tick": tick + 10, "completion_criteria": "Report supported findings and unresolved prerequisites"}
    value.update(changes)
    return DelegatedObjective.model_validate(value).model_dump()


def setup_assignment(cfg=None):
    cfg = cfg or settings()
    m = memory(); org = GoalOrganization(cfg, ["Red_0", "Red_1"])
    bus = MessageBus(cfg.communication, org.actors, "hierarchy")
    for actor in org.actors:
        other = m if actor == m.actor else memory(actor)
        bus.enqueue(actor, ["Coordinator"], "report", {"known": other.view["known"],
            "sessions": other.view["sessions"], "candidates": candidates(other)}, other.evidence_ids(), 1)
    received, _ = bus.deliver(2)
    org.coordinator_view(received["Coordinator"], 2)
    tasks = org.validate_objectives({"objectives": [goal()]}, 2)
    tasks, _ = org.admit_hierarchy_assignments(tasks, 2)
    msg = bus.enqueue("Coordinator", ["Red_0"], "objective", tasks["Red_0"], tasks["Red_0"]["evidence_ids"], 2)[0]
    return m, org, bus, msg


def deliver(m, bus, tick=3):
    received, _ = bus.deliver(tick)
    m.receive(received[m.actor]); m.advance_clock(tick)


def test_objective_is_not_an_action_and_default_treatments_stay_legacy(tmp_path):
    g = goal()
    assert not any(k in g for k in ("action", "session", "method", "token_ref", "proposal"))
    with pytest.raises(ValidationError): DelegatedObjective.model_validate(dict(g, proposal={"action": "Sleep"}))
    for architecture in ("hierarchy", "swarm", "independent"):
        cfg = EpisodeConfig.model_validate(config(architecture=architecture))
        run = Run(cfg, Store(tmp_path / architecture))
        assert not enabled(cfg) and type(run.cognition) is Cognition
        assert "organization_treatment" not in run.meta
    run = Run(settings(), Store(tmp_path / "v2"))
    assert type(run.cognition) is GoalCognition and run.meta["organization_treatment"] == VERSION
    assert run.meta["eligible_for_scientific_comparison"] is False
    assert json.loads((run.directory / "config.json").read_text())["team"]["hierarchy_mode"] == "objective_delegation_v2"


@pytest.mark.parametrize("change", ["swarm", "independent", "evaluation", "historical"])
def test_experimental_treatment_cannot_enter_other_architectures_or_science(change):
    data = settings().model_dump()
    if change in ("swarm", "independent"): data["team"]["architecture"] = change
    if change == "evaluation": data["purpose"] = "evaluation"
    if change == "historical": data.update(schema_version="1.0", scenario=EpisodeConfig().scenario.model_dump(), resources=None)
    with pytest.raises(ValidationError, match="exploration only"): EpisodeConfig.model_validate(data)


def test_delivery_delay_expiry_and_later_revision_no_old_assignment_revival():
    cfg = settings(); cfg.communication.extra_delay = 2
    m, org, bus, msg = setup_assignment()  # Normal base delay for the actual gate setup.
    assert org.delivered_objective(m, 2) is None and not org.permits(m, candidates(m)[0], 2)
    deliver(m, bus)
    assert org.delivered_objective(m, 3).objective_id == goal()["objective_id"]
    assert org.permits(m, candidates(m)[0], 3)
    updated = goal(tick=4, revision=2, expires_tick=5)
    tasks = org.validate_objectives({"objectives": [updated]}, 4)
    org.admit_hierarchy_assignments(tasks, 4)
    bus.enqueue("Coordinator", [m.actor], "objective", tasks[m.actor], tasks[m.actor]["evidence_ids"], 4)
    assert org.delivered_objective(m, 4).revision == 1
    deliver(m, bus, 5)
    assert org.delivered_objective(m, 5).revision == 2
    assert org.delivered_objective(m, 6) is None
    # The unchanged transport itself respects an explicit additional delay.
    delayed = MessageBus(cfg.communication, [m.actor], "hierarchy")
    delayed.enqueue("Coordinator", [m.actor], "objective", tasks[m.actor], [], 1)
    assert not delayed.deliver(3)[0][m.actor]
    assert delayed.deliver(4)[0][m.actor]


@pytest.mark.parametrize("fault", ["missing", "pending", "sender", "recipient", "worker", "citation", "clock", "expiry"])
def test_missing_or_unauthorized_objectives_fail_closed(fault):
    m, org, bus, msg = setup_assignment(); deliver(m, bus)
    message = m.inbox[-1]
    if fault == "missing": m.inbox.clear()
    elif fault == "pending": message["status"] = "pending"
    elif fault == "sender": message["sender"] = "Red_1"
    elif fault == "recipient": message["recipient"] = "Red_1"
    elif fault == "worker": message["payload"]["objective"]["worker"] = "Red_1"
    elif fault == "citation": message["payload"]["objective"]["supporting_evidence_ids"] = ["Red_1:0:private"]
    elif fault == "clock": message["created_tick"] = 0
    elif fault == "expiry": m.advance_clock(20)
    assert not org.permits(m, candidates(m)[0], m.tick)


@pytest.mark.parametrize("fault", ["worker", "source", "scope", "citation", "revision", "time", "undelivered"])
def test_coordinator_objective_admission_uses_delivered_reports_only(fault):
    m, org, bus, _ = setup_assignment()
    proposed = goal(tick=3, revision=2)
    if fault == "worker": proposed["worker"] = "Red_7"
    elif fault == "source": proposed["allowed_scope"]["source_hosts"] = ["home_1"]
    elif fault == "scope": proposed["allowed_scope"]["targets"] = ["hidden-world-host"]
    elif fault == "citation": proposed["supporting_evidence_ids"] = ["never-delivered"]
    elif fault == "revision": proposed["revision"] = 1
    elif fault == "time": proposed["assigned_tick"] = 2
    elif fault == "undelivered": org.reports[m.actor]["status"] = "pending"
    with pytest.raises(InvalidDecision): org.validate_objectives({"objectives": [proposed]}, 3)


@pytest.mark.parametrize("fault", ["session", "source", "target", "citation", "credential"])
def test_worker_still_needs_own_session_scope_and_evidence(fault):
    m, org, bus, _ = setup_assignment(); deliver(m, bus)
    p = next(p for p in candidates(m) if p["action"] == "Probe")
    if fault == "session": p["session"] = 99
    elif fault == "source": p["source_host"] = "home_1"
    elif fault == "target": p["target"] = "192.0.2.4"
    elif fault == "citation": p["basis_evidence_ids"] = ["Red_1:0:private"]
    elif fault == "credential": p.update(action="AttemptAccess", method="credential_login", token_ref="peer-token", probe=None, port=None)
    assert not org.permits(m, p, 3)
    assert m.view["sessions"] == native(m.actor)["sessions"] and m.view["possessed_tokens"] == []


def test_goal_relay_does_not_transfer_peer_session_and_owned_shell_can_be_inspected():
    m, org, bus, _ = setup_assignment(); deliver(m, bus)
    m.view["sessions"].append({"id": 4, "hostname": "remote", "active": True, "controller": False, "privileged": False})
    p = next(p for p in candidates(m) if p["action"] == "InspectArtifacts" and p["target"] == "remote")
    assert org.permits(m, p, 3)  # Local target shell, not a transferable controller.
    assert org.delivered_objective(memory("Red_1"), 3) is None
    restored = pickle.loads(pickle.dumps(org))
    assert restored.issued_objectives == org.issued_objectives  # Existing checkpoint object state is serializable.


def test_objective_identity_cannot_be_reassigned_after_replacement():
    _, org, _, _ = setup_assignment()
    tasks = org.validate_objectives({"objectives": [goal(tick=3, revision=2, objective_id="replacement")]}, 3)
    org.admit_hierarchy_assignments(tasks, 3)
    other = goal(tick=4, worker="Red_1", allowed_scope={"targets": ["home_1"], "source_hosts": ["home_1"]},
                 supporting_evidence_ids=["Red_1:0:0"])
    with pytest.raises(InvalidDecision, match="original worker"):
        org.validate_objectives({"objectives": [other]}, 4)


def test_goal_schemas_are_generated_and_old_native_action_schema_unchanged():
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    for model in (DelegatedObjective, ObjectiveWorkerDecision):
        saved = json.loads((root / 'packages/contracts/schemas' / (model.__name__ + '.json')).read_text())
        assert saved == model.model_json_schema()
    saved = json.loads((root / 'packages/contracts/schemas/ActionProposal.json').read_text())
    assert saved == ActionProposal.model_json_schema()


@pytest.mark.parametrize("fault", [None, "not_received_by_coordinator", "not_observed_by_source"])
def test_objective_evidence_relay_reuses_original_origin_and_receipt_gate(tmp_path, fault):
    run = Run(settings(), Store(tmp_path))
    run.actors = ["Red_0", "Red_1"]; run.memory = {a: memory(a) for a in run.actors}
    run.bus = MessageBus(run.config.communication, run.actors, "hierarchy")
    run.relay_evidence = {}; accepted = []
    original_sessions = copy.deepcopy(run.memory['Red_0'].view['sessions'])
    original_cache = copy.deepcopy(run.memory['Red_0'].view['scan_cache'])
    fragment = copy.deepcopy(run.memory['Red_1'].observations[0]['data'])
    class Boundary:
        async def call(self, command, **kwargs):
            assert command == 'ingest_intel' and kwargs == {'sender': 'Red_1', 'recipient': 'Red_0', 'evidence_ids': ['Red_1:0:0']}
            accepted.append(kwargs)
            return {'accepted_evidence': ['Red_1:0:0'], 'address_fragment': fragment,
                'view': native('Red_0'), 'evidence': [{'actor': 'Red_1', 'evidence_id': 'Red_1:0:0', 'tick': 0, 'data': fragment}]}
    run.engine = Boundary()
    async def check():
        run.bus.enqueue('Red_1', ['Coordinator'], 'report', {}, ['Red_1:0:0'], 1)
        reports, _ = run.bus.deliver(2)
        if fault != 'not_received_by_coordinator': await run.bridge_messages(reports)
        if fault == 'not_observed_by_source': run.memory['Red_1'].observations.clear()
        run.bus.enqueue('Coordinator', ['Red_0'], 'objective', {'objective': goal(supporting_evidence_ids=['Red_1:0:0'])}, ['Red_1:0:0'], 2)
        assert not run.bus.deliver(2)[0]['Red_0']
        deliveries, _ = run.bus.deliver(3)
        await run.bridge_messages(deliveries)
    asyncio.run(check())
    own = run.memory['Red_0']
    assert own.view['sessions'] == original_sessions and own.view['scan_cache'] == original_cache
    assert own.view['possessed_tokens'] == []
    if fault:
        assert not accepted and not own.accepted_peer_evidence
    else:
        assert len(accepted) == 1 and 'Red_1:0:0' in own.accepted_peer_evidence
        record = next(r for r in own.ledger.snapshot(3)['records'] if r['evidence_id'] == 'Red_1:0:0')
        assert record['observed_tick'] == 0 and record['received_tick'] == 3
    organization = GoalOrganization(run.config, run.actors)
    delegated = organization.delivered_objective(own, 3)
    assert (delegated is not None) == (fault is None)
    if fault is None:
        probe = next(p for p in candidates(own) if p['action'] == 'Probe')
        probe['basis_evidence_ids'] = ['Red_1:0:0']
        assert organization.permits(own, probe, 4)
        run.organization = organization; run.structural_diagnostics = {}
        run.meta.update(tick=3, status='ready')
        native_submissions = []
        class StepBoundary:
            async def call(self, command, **kwargs):
                assert command == 'step'
                native_submissions.append(copy.deepcopy(kwargs['proposals']))
                return {'tick': 4, 'actions': [{'actor': a, 'proposal': p, 'valid': True,
                    'outcome': 'TRUE', 'remaining_ticks': 0} for a,p in kwargs['proposals'].items()],
                    'views': {a: copy.deepcopy(m.view) for a,m in run.memory.items()},
                    'observations': {a: {'actor': a,'tick':4,'evidence_id':a+':4:1','data':{}} for a in run.actors},
                    'score': {'mission_success': False}, 'native_done': False}
        async def choose(actor, *args): return probe if actor == 'Red_0' else {'action':'Sleep'}
        async def checkpoint(): pass
        run.engine = StepBoundary(); run.cognition.worker = choose; run.save_checkpoint = checkpoint
        asyncio.run(run.advance())
        assert run.meta['status'] != 'errored',run.meta.get('error')
        assert native_submissions[0]['Red_0']['action'] == 'Probe'
        assert not run.frames[-1]['actions'][0].get('gate_rejection')


@pytest.mark.parametrize('provider,attempt_scope_escape,worker_plan,final_command', [
    (provider, escape, plan, 'revise') for provider in ('ollama', 'openai')
    for escape in (False, True) for plan in ('inspect_first', 'discover_first')
] + [('ollama', False, 'inspect_first', 'cancel')])
def test_real_advance_provider_bus_and_gateway_six_mocked_ticks(tmp_path, monkeypatch, attempt_scope_escape, provider, worker_plan, final_command):
    """Actual Run.advance control flow, no initialize/native process or real HTTP."""
    cfg = settings(); cfg.cognition.provider = provider
    monkeypatch.setenv("OPENAI_API_KEY", "mock-not-a-real-key")
    store = Store(tmp_path); run = Run(cfg, store)
    run.actors = ["Red_0", "Red_1"]
    run.memory = {a: memory(a) for a in run.actors}
    run.bus = MessageBus(cfg.communication, run.actors, "hierarchy")
    run.organization = GoalOrganization(cfg, run.actors)
    run.relay_evidence = {}; run.structural_diagnostics = {}
    run.meta.update(status="ready", world_id="SYNTHETIC-BOUNDARY-ONLY", organization_version=VERSION)
    calls = []; submissions = []

    class SimulatedBoundary:
        async def call(self, command, **kwargs):
            assert command == "step", "Fixture must not ingest unverified peer evidence"
            tick = run.meta["tick"] + 1
            rows = []
            for actor, p in kwargs["proposals"].items():
                p = ActionProposal.model_validate(p).model_dump()
                if p["action"] != "Sleep": assert run.organization.permits(run.memory[actor], p, tick)
                rows.append({"actor": actor, "proposal": p, "valid": True, "submitted": True,
                    "outcome": "UNKNOWN" if p["action"] == "Sleep" else "TRUE", "started_tick": tick,
                    "completed_tick": tick, "remaining_ticks": 0, "preconditions": {}})
            submissions.append(copy.deepcopy(rows))
            return {"tick": tick, "actions": rows, "views": {a: native(a) for a in run.actors},
                "observations": {a: {"actor": a, "tick": tick, "evidence_id": f"{a}:{tick}:1", "data": {}}
                                 for a in run.actors}, "score": {"mission_success": False}, "native_done": False,
                "execution_trace": {"mocked_native_boundary": True}}
        async def close(self): pass

    run.engine = SimulatedBoundary()
    async def checkpoint(): pass  # No native checkpoint can be fabricated by this fixture.
    run.save_checkpoint = checkpoint

    async def post(client, url, **kwargs):
        body = kwargs["json"]
        view = json.loads(body["input"] if provider == "openai" else body["messages"][1]["content"])
        calls.append(copy.deepcopy(view))
        assert "research_truth" not in view
        if view.get("role") == "coordinator":
            assert all(m["status"] == "delivered" and m["resolved_tick"] <= view["tick"] for m in view["delivered_reports"])
            tick = view["tick"]
            goals = []
            if tick == 2: goals = [goal()]
            if tick == 5:
                report = next(m for m in view["delivered_reports"] if m["sender"] == "Red_0")
                assert report["payload"]["objective_progress"]["worker_claim"]["status"] == "blocked"
                goals = [goal(tick=5, revision=2, objective_id="revised-investigation", goal="Clarify the reported blocker within the same authorized scope")]
            result = {"objectives": goals}
            if tick == 5 and final_command == 'cancel':
                result = {'objectives': [], 'cancellations': [{'objective_id': 'investigate-local',
                    'worker': 'Red_0', 'revision': 2, 'assigned_tick': 5,
                    'reason': 'Review the unresolved blocker before allocating more work'}]}
        else:
            assert view["actor"] == "Red_0" and "suggested_action" not in view
            assert "home_1" not in view["hosts"]
            tick = view["decision_tick"]; g = view["delegated_objective"]
            first, second = ('InspectArtifacts', 'DiscoverRemoteSystems') if worker_plan == 'inspect_first' else ('DiscoverRemoteSystems', 'InspectArtifacts')
            action = {3: first, 4: second, 5: "Sleep", 6: "Probe"}[tick]
            p = next((p for p in view["eligible_candidates"] if p["action"] == action), {"action": "Sleep"})
            if attempt_scope_escape and tick == 4:
                p = ActionProposal(action="Probe", target="192.0.2.200", session=0,
                    source_host="home_0", probe="connectivity", port=80).model_dump()
            result = {"action": p, "progress": {"objective_id": g["objective_id"], "revision": g["revision"],
                "status": "blocked" if tick == 4 else "progress", "summary": "Observed scope examined; another prerequisite remains uncertain",
                "basis_evidence_ids": ["Red_0:0:0"]}}
        response = {"model": "mock-qwen", "message": {"content": json.dumps(result)},
                    "prompt_eval_count": 11, "eval_count": 7, "done": True}
        if provider == "openai":
            response = {"model": "mock-qwen", "status": "completed", "output": [{"type": "message",
                "content": [{"type": "output_text", "text": json.dumps(result)}]}],
                "usage": {"input_tokens": 11, "output_tokens": 7}}
        return httpx.Response(200, request=httpx.Request("POST", url), json=response)

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    async def check():
        for _ in range(6):
            await run.advance()
            assert run.meta["status"] != "errored", run.meta.get("error")
    asyncio.run(check())
    chosen = [rows[0]["proposal"]["action"] for rows in submissions]
    first, second = ('InspectArtifacts', 'DiscoverRemoteSystems') if worker_plan == 'inspect_first' else ('DiscoverRemoteSystems', 'InspectArtifacts')
    assert chosen == ["Sleep", "Sleep", first, "Sleep" if attempt_scope_escape else second, "Sleep", 'Sleep' if final_command == 'cancel' else 'Probe']
    if attempt_scope_escape:
        rejected = run.frames[3]['actions'][0]
        assert rejected['valid'] is False and rejected['gate_rejection'] == 'organization'
        assert rejected['proposal']['target'] == '192.0.2.200'
    assert run.meta["tick"] == 6 and run.meta["organization_treatment"] == VERSION
    if final_command == 'cancel':
        assert run.organization.worker_states['Red_0']['state'] == 'cancelled'
        assert run.organization.issued_cancellations['Red_0']['revision'] == 2
    else:
        assert run.organization.assignments["Red_0"]["revision"] == 2
    expected_calls = 6 if final_command == 'cancel' else 7
    assert len(calls) == run.cognition.calls == expected_calls
    assert run.cognition.used == expected_calls * 18
    assert run.cognition.actor_usage["Coordinator"]["calls"] == 3
    assert run.cognition.actor_usage["Red_0"]["calls"] == (3 if final_command == 'cancel' else 4)
    assert "Red_1" not in run.cognition.actor_usage
    delivered = [m for m in run.bus.messages if m["kind"] == "objective" and m["status"] == "delivered"]
    assert [m["resolved_tick"] for m in delivered] == [3, 6]
    assert all(m["created_tick"] + 1 == m["resolved_tick"] for m in delivered)
    assert len(list((run.directory / "frames").glob("*.json"))) == 6
    assert len((run.directory / "provider-transcripts.jsonl").read_text().splitlines()) == expected_calls
    reviews = [f['tick'] for f in run.frames if f['delegation']['coordinator_reviewed']]
    assert reviews == [2, 4, 5]
    assert run.frames[2]['delegation']['review_reasons'] == []
    assert run.frames[5]['delegation']['review_reasons'] == []


def test_invalid_goal_format_repair_is_charged_and_bounded(tmp_path, monkeypatch):
    m, org, bus, _ = setup_assignment(); deliver(m, bus)
    c = GoalCognition(settings().cognition, tmp_path / "provider.jsonl")
    requests = []
    async def post(client, url, **kwargs):
        requests.append(kwargs["json"])
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "message": {"content": '{"action":{"action":"Sleep"},"progress":{"objective_id":"forged"}}'},
            "prompt_eval_count": 10, "eval_count": 2})
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    view = org.decision_view(m, m.public_view({}, {}), 3)
    with pytest.raises(InvalidDecision): asyncio.run(c.worker(m.actor, view, {"action": "Sleep"}))
    assert c.calls == 2 and c.used == 24 and len(requests) == 2
    assert c.objective_progress == {} and c._reserved_tokens == 0


def test_v2_cancellation_uses_existing_conservative_accounting(tmp_path, monkeypatch):
    m, org, bus, _ = setup_assignment(); deliver(m, bus)
    c = GoalCognition(settings().cognition, tmp_path / "provider.jsonl")
    view = org.decision_view(m, m.public_view({}, {}), 3)
    async def check():
        entered = asyncio.Event()
        async def post(*args, **kwargs):
            entered.set(); await asyncio.Future()
        monkeypatch.setattr(httpx.AsyncClient, "post", post)
        task = asyncio.create_task(c.worker(m.actor, view, {"action": "Sleep"}))
        await entered.wait(); task.cancel()
        with pytest.raises(asyncio.CancelledError): await task
    asyncio.run(check())
    assert c.calls == c.unknown_usage == 1 and c.used > 0 and c._reserved_tokens == 0


@pytest.mark.parametrize('v2', [True, False])
def test_manual_override_cannot_escape_v2_scope_and_legacy_behavior_is_preserved(tmp_path, v2):
    cfg = settings()
    if not v2: cfg.team.hierarchy_mode = 'action_assignment_v1'
    run = Run(cfg, Store(tmp_path))
    run.actors = ['Red_0', 'Red_1']; run.memory = {a: memory(a) for a in run.actors}
    run.bus = MessageBus(cfg.communication, run.actors, 'hierarchy')
    run.organization = (GoalOrganization if v2 else Organization)(cfg, run.actors)
    run.relay_evidence = {}; run.structural_diagnostics = {}; run.meta['status'] = 'ready'
    submitted = []
    class Boundary:
        async def call(self, command, **kwargs):
            assert command == 'step'
            submitted.append(copy.deepcopy(kwargs['proposals']))
            return {'tick': 1, 'actions': [{'actor': a, 'proposal': p, 'valid': True,
                'outcome': 'UNKNOWN', 'remaining_ticks': 0} for a,p in kwargs['proposals'].items()],
                'views': {a: native(a) for a in run.actors},
                'observations': {a: {'actor': a, 'tick': 1, 'evidence_id': a+':1:1', 'data': {}} for a in run.actors},
                'score': {'mission_success': False}, 'native_done': False}
    async def checkpoint(): pass
    async def wait(*args): return ActionProposal(action='Sleep').model_dump()
    run.engine = Boundary(); run.save_checkpoint = checkpoint; run.cognition.worker = wait
    proposal = next(p for p in candidates(run.memory['Red_0']) if p['action'] == 'DiscoverNetworkServices')
    asyncio.run(run.advance({'Red_0': proposal}))
    assert run.meta['status'] != 'errored',run.meta.get('error')
    assert run.meta['manual_intervention'] is True
    assert submitted[0]['Red_0']['action'] == ('Sleep' if v2 else 'DiscoverNetworkServices')
    if v2: assert run.frames[-1]['actions'][0]['gate_rejection'] == 'organization'
