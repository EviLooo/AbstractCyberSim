"""Citation visibility is not target proof or forwarding permission.

Source-only reconstructions and explicitly mocked service flows; no native
episode, provider HTTP request, or alteration of historical evidence.
"""
import ast
import asyncio
import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.app.beliefs import perceived_action
from backend.app.knowledge import PrivateMemory
from backend.app.policies import Organization, key
from backend.app.research_agents import candidates
from backend.app.runs import Run
from backend.app.transport import MessageBus
from packages.contracts.models import ActionProposal, EpisodeConfig
from packages.contracts.research_catalog import PUBLIC_CATALOG
from tests.research.helpers import config
from tests.research.test_swarm_mock_qualification import swarm

ROOT = Path(__file__).resolve().parents[2]
HISTORY = ROOT / ".local/swarm-llm-pilot/703748a392b64db1846699a38a8edd5e/runs/b4cccfa7857d4a0d997b5e94ebe3505a"


def memory(actor="Red_1", temporal=True):
    result = PrivateMemory(actor, SimpleNamespace(enabled=True, observation_delay=0, stale_after=8)
                           if temporal else None)
    view = {"actor": actor, "sessions": [{"id": 0, "hostname": "owned", "active": True,
        "controller": True, "privileged": False}], "scan_cache": {"0": {}},
        "known": {"hostname": ["owned"], "ip_address": ["10.0.0.1", "10.0.0.2"], "subnet": []},
        "possessed_tokens": [], "catalog": PUBLIC_CATALOG, "pending_action": None}
    result.observe({"actor": actor, "evidence_id": actor+":0:0", "tick": 0,
        "data": {"owned": {"System info": {"Hostname": "owned"}}}}, view)
    result.advance_clock(2)
    return result


def report(mem, eid="Red_0:1:1", host="10.0.0.2", *, origin="Red_0", observed=1, received=2,
           accepted=True, fields=None):
    fields = fields or {"Interface": [{"IP Address": host}]}
    fragment = {host: copy.deepcopy(fields)}
    item = {"actor": origin, "evidence_id": eid, "tick": observed, "data": fragment}
    if accepted:
        mem.accepted_peer_evidence.add(eid)
    mem.report(fragment, [eid], origin, received, [item])
    return item


@pytest.fixture(scope="module")
def gate():
    # Run the actual shared gate body in memory, without constructing an engine
    # or introducing a new production API just to expose this validation block.
    source = (ROOT / "backend/app/runs.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    advance = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef) and n.name == "advance")
    block = next(n for n in ast.walk(advance) if isinstance(n, ast.For)
        and ast.get_source_segment(source, n).startswith("for actor, proposal in list(proposals.items()):")
        and any(isinstance(c, ast.Constant) and c.value == "private_evidence_available" for c in ast.walk(n)))
    wrapper = ast.parse("def apply(self, proposals):\n organization_rejections = {}\n pass\n return proposals, organization_rejections\n")
    wrapper.body[0].body[1] = copy.deepcopy(block)
    ast.fix_missing_locations(wrapper)
    scope = {}
    exec(compile(wrapper, "<original Run.advance evidence gate>", "exec"), scope)
    def apply(mem, proposal):
        proposals, rejected = scope["apply"](SimpleNamespace(memory={mem.actor: mem}),
                                             {mem.actor: copy.deepcopy(proposal)})
        return proposals[mem.actor], rejected.get(mem.actor)
    return apply


@pytest.mark.parametrize("temporal", [True, False])
def test_per_host_ids_and_distinct_origins_are_preserved(temporal):
    mem = memory(temporal=temporal)
    first = {"actor": "Red_0", "evidence_id": "Red_0:0:1", "tick": 0,
             "data": {"10.0.0.1": {"Interface": [{"IP Address": "10.0.0.1"}]}}}
    second = {"actor": "Red_0", "evidence_id": "Red_0:1:2", "tick": 1,
              "data": {"10.0.0.2": {"Interface": [{"IP Address": "10.0.0.2"}]}}}
    fragment = dict(first["data"], **second["data"])
    ids = [first["evidence_id"], second["evidence_id"]]
    original = copy.deepcopy((fragment, first, second))
    mem.accepted_peer_evidence.update(ids)
    mem.report(fragment, ids, "Red_0", 2, [first, second])
    report(mem, "Red_2:0:3", origin="Red_2", observed=0)
    assert mem.reported_hosts["10.0.0.1"]["evidence_ids"] == ["Red_0:0:1"]
    assert mem.reported_hosts["10.0.0.2"]["evidence_ids"] == ["Red_0:1:2", "Red_2:0:3"]
    assert mem.reported_hosts["10.0.0.2"]["origins"] == ["Red_0", "Red_2"]
    assert mem.peer_citation_records["Red_0:1:2"] == {
        "origin": "Red_0", "observed_tick": 1, "received_tick": 2, "hosts": ["10.0.0.2"]}
    assert mem.reported_hosts["10.0.0.2"]["last_tick"] == 1
    assert (fragment, first, second) == original


def test_replay_does_not_refresh_observation_or_receipt():
    mem = memory()
    item = report(mem)
    before = copy.deepcopy((mem.reported_hosts, mem.peer_citation_records, mem.ledger.history))
    mem.report(item["data"], [item["evidence_id"]], "Red_0", 6, [item])
    assert (mem.reported_hosts, mem.peer_citation_records, mem.ledger.history) == before


@pytest.mark.parametrize("case", ["inbox_only", "accepted_only", "projection_only", "bare_fragment",
                                 "wrong_origin", "future_observation", "future_receipt", "missing_host"])
def test_unsupported_references_never_become_citable(case):
    mem = memory()
    eid = "Red_0:1:1"
    mem.receive([{"kind": "claim", "sender": "Red_0", "evidence_ids": [eid], "status": "delivered"}])
    if case == "accepted_only":
        mem.accepted_peer_evidence.add(eid)
    elif case == "projection_only":
        report(mem, accepted=False)
    elif case == "bare_fragment":
        mem.accepted_peer_evidence.add(eid)
        mem.report({"10.0.0.2": {"Interface": []}}, [eid], "Red_0", 2)
    elif case == "wrong_origin":
        report(mem, origin="Red_2")
    elif case == "future_observation":
        report(mem, observed=3)
    elif case == "future_receipt":
        report(mem, received=3)
    elif case == "missing_host":
        mem.accepted_peer_evidence.add(eid)
        mem.report({}, [eid], "Red_0", 2, [{"actor": "Red_0", "evidence_id": eid,
            "tick": 1, "data": {"unprojected": {"System info": {"Hostname": "hidden"}}}}])
    assert eid not in mem.citation_evidence_ids()


def test_citation_is_distinct_from_forwarding_and_has_no_access_effects():
    mem = memory()
    original_native = copy.deepcopy(mem.view)
    forwardable = mem.evidence_ids()
    report(mem, fields={"Interface": [{"IP Address": "10.0.0.2"}],
        "Sessions": [{"id": 9, "controller": True, "privileged": True}],
        "reported_token_ref": "not-acquired", "scan_cache": {"9": {"target": [22]}}})
    assert "Red_0:1:1" in mem.citation_evidence_ids()
    assert mem.evidence_ids() == forwardable
    assert mem.view == original_native
    assert mem.citation_evidence_ids() == sorted(mem.citation_evidence_ids())


@pytest.mark.parametrize("architecture", ["swarm", "hierarchy"])
def test_real_delivery_bridge_keeps_origin_groups_and_access_local(architecture):
    """Only ingest_intel is mocked; no engine process or episode is created."""
    cfg = EpisodeConfig.model_validate(config(workers=4, architecture=architecture))
    actors = ["Red_0", "Red_1", "Red_2", "Red_3"]
    memories = {a: memory(a) for a in actors}
    registry = {}
    for actor, target in (("Red_0", "10.0.0.2"), ("Red_2", "10.0.0.3")):
        eid = actor + ":1:address"
        delta = {"actor": actor, "tick": 1, "evidence_id": eid,
                 "data": {target: {"Interface": [{"IP Address": target}]}}}
        registry[eid] = delta
        memories[actor].observe(delta, copy.deepcopy(memories[actor].view))
    ids = sorted(registry)
    ingests, events = [], []
    class Engine:
        async def call(self, method, **params):
            assert method == "ingest_intel"  # No create, step, native validation or inference.
            ingests.append(copy.deepcopy(params))
            records = [copy.deepcopy(registry[eid]) for eid in params["evidence_ids"]
                       if registry[eid]["actor"] == params["sender"]]
            fragment = {h: fields for record in records for h, fields in record["data"].items()}
            raw = copy.deepcopy(memories[params["recipient"]].view)
            raw.update(sessions=[{"id": 99}], scan_cache={"99": {"private": [22]}},
                       possessed_tokens=["not-projected"])
            return {"accepted_evidence": [r["evidence_id"] for r in records],
                    "evidence": records, "address_fragment": fragment, "view": raw}
    run = SimpleNamespace(config=cfg, actors=actors, memory=memories, relay_evidence={},
        engine=Engine(), id="offline-unit-only", store=SimpleNamespace(event=lambda _, e: events.append(e)))
    bus = MessageBus(cfg.communication, actors, architecture)
    before = copy.deepcopy(memories["Red_1"].view)

    async def check():
        if architecture == "hierarchy":
            for eid in ids:
                bus.enqueue(registry[eid]["actor"], ["Coordinator"], "report", {}, [eid], 1)
            delivered, _ = bus.deliver(2)
            await Run.bridge_messages(run, delivered)
            assert not ingests and run.relay_evidence == {eid: 2 for eid in ids}
            bus.enqueue("Coordinator", ["Red_1"], "assignment", {}, ids, 2)
            memories["Red_1"].advance_clock(3)
            delivered, _ = bus.deliver(3)
        else:
            for eid in ids:
                bus.enqueue(registry[eid]["actor"], ["Red_1"], "claim", {}, [eid], 1)
            delivered, _ = bus.deliver(1)
            await Run.bridge_messages(run, delivered)
            assert not ingests and not set(ids) & set(memories["Red_1"].citation_evidence_ids())
            delivered, _ = bus.deliver(2)
        await Run.bridge_messages(run, delivered)
    asyncio.run(check())
    recipient = memories["Red_1"]
    assert set(ids) <= set(recipient.citation_evidence_ids())
    assert recipient.reported_hosts["10.0.0.2"]["evidence_ids"] == [ids[0]]
    assert recipient.reported_hosts["10.0.0.3"]["evidence_ids"] == [ids[1]]
    assert [item["sender"] for item in ingests] == ["Red_0", "Red_2"]
    assert recipient.view["sessions"] == before["sessions"]
    assert recipient.view["scan_cache"] == before["scan_cache"]
    assert recipient.view["possessed_tokens"] == before["possessed_tokens"]
    assert not set(ids) & set(recipient.evidence_ids())
    assert all(r["observed_tick"] == 1 and r["received_tick"] == (3 if architecture == "hierarchy" else 2)
               for r in recipient.peer_citation_records.values())


def test_rejected_forged_claim_cannot_enable_a_reference():
    cfg = EpisodeConfig.model_validate(config(workers=2, architecture="swarm"))
    memories = {a: memory(a) for a in ("Red_0", "Red_1")}
    events = []
    class Engine:
        async def call(self, *args, **kwargs):
            pytest.fail("Rejected provenance must not reach engine ingestion")
    run = SimpleNamespace(config=cfg, actors=list(memories), memory=memories,
        relay_evidence={}, engine=Engine(), id="offline-unit-only",
        store=SimpleNamespace(event=lambda _, e: events.append(e)))
    bus = MessageBus(cfg.communication, run.actors, "swarm")
    # A real origin's ID cannot be forwarded by another worker as its own claim.
    bus.enqueue("Red_0", ["Red_1"], "claim", {}, ["Red_1:0:0", "Red_0:1:unobserved"], 0)
    delivered, _ = bus.deliver(1)
    asyncio.run(Run.bridge_messages(run, delivered))
    assert len(events) == 2 and all(e["type"] == "intel_rejected" for e in events)
    assert "Red_0:1:unobserved" not in memories["Red_1"].citation_evidence_ids()
    assert not memories["Red_1"].accepted_peer_evidence


def test_own_delivered_evidence_and_research_records_remain_citable():
    mem = memory()
    for tick in range(1, 19):
        mem.observe({"actor": mem.actor, "evidence_id": f"Red_1:{tick}:local", "tick": tick,
            "data": {"owned": {"Research evidence": [{"kind": "artifact", "text": "known"}]}}}, mem.view)
    assert "Red_1:0:0" in mem.citation_evidence_ids()
    assert "Red_1:0:0" not in mem.evidence_ids()  # Forwarding remains bounded at 16.
    assert {r["evidence_id"] for r in mem.research_evidence} <= set(mem.citation_evidence_ids())
    delayed = PrivateMemory("Red_1", SimpleNamespace(enabled=True, observation_delay=2, stale_after=8))
    delayed.observe({"evidence_id": "Red_1:0:0", "tick": 0, "data": {}}, mem.view)
    delayed.observe({"evidence_id": "Red_1:1:1", "tick": 1, "data": {}}, mem.view)
    assert "Red_1:1:1" not in delayed.citation_evidence_ids()


@pytest.mark.parametrize("citations,accepted", [([], True), (["Red_0:1:1"], True),
    (["Red_0:0:2"], True), (["Red_0:0:2", "Red_0:1:1"], True),
    (["Red_0:1:1", "fabricated"], False)])
def test_optional_and_mixed_citations_use_visibility_not_target_entailment(gate, citations, accepted):
    mem = memory()
    report(mem)
    report(mem, "Red_0:0:2", host="10.0.0.1", observed=0)
    proposal = next(p for p in candidates(mem) if p["action"] == "DiscoverNetworkServices")
    proposal["basis_evidence_ids"] = citations
    original = copy.deepcopy(proposal)
    admitted, rejection = gate(mem, proposal)
    assert (rejection is None) is accepted
    assert proposal == original  # Never drop a model citation to manufacture admission.
    assert "Red_0:0:2" not in mem.reported_hosts["10.0.0.2"]["evidence_ids"]
    if accepted:
        assert admitted == proposal
    else:
        assert admitted["action"] == "Sleep"
    proposal["target"] = "10.0.0.250"
    assert gate(mem, proposal)[1] is not None  # Visibility never unlocks unknown targets.


def test_unrelated_visible_reference_was_not_previously_a_target_proof_requirement(gate):
    mem = memory()
    proposal = next(p for p in candidates(mem) if p["action"] == "DiscoverNetworkServices")
    proposal["basis_evidence_ids"] = ["Red_1:0:0"]  # Source-host observation, not target .2.
    old_visible = {r["evidence_id"] for r in mem.research_evidence} | set(mem.evidence_ids())
    assert set(proposal["basis_evidence_ids"]) <= old_visible
    assert gate(mem, proposal)[1] is None
    assert "10.0.0.2" not in mem.observations[0]["data"]


@pytest.mark.parametrize("architecture", ["independent", "swarm", "hierarchy"])
def test_common_gate_and_organization_rules_remain_separate(gate, architecture):
    cfg = EpisodeConfig.model_validate(config(workers=2, architecture=architecture))
    mem = memory()
    proposal = next(p for p in candidates(mem) if p["action"] == "DiscoverNetworkServices")
    proposal["basis_evidence_ids"] = ["Red_0:1:1"]
    org = Organization(cfg, ["Red_0", "Red_1"])
    bus = MessageBus(cfg.communication, org.actors, architecture)
    if architecture == "independent":
        with pytest.raises(ValueError, match="topology"):
            bus.enqueue("Red_0", ["Red_1"], "claim", {}, ["Red_0:1:1"], 1)
        assert gate(mem, proposal)[1] is not None
        return
    report(mem)
    assert gate(mem, proposal)[1] is None
    if architecture == "hierarchy":
        assert org.assigned(mem, 2)["action"] == "Sleep"  # A peer claim is no assignment.
        mem.receive([{"kind": "assignment", "created_tick": 1, "sender": "Coordinator",
                      "payload": {"proposal": proposal}}])
        assert org.assigned(mem, 2) == proposal
        for alteration in ({"session": 9}, {"source_host": "unowned"},
                           {"basis_evidence_ids": ["fabricated"]}):
            mem.inbox[-1]["payload"]["proposal"] = dict(proposal, **alteration)
            assert org.assigned(mem, 2)["action"] == "Sleep"
    else:
        attempt = dict(proposal, action="AttemptAccess", method="web_rfi")
        assert org.admit_swarm(mem, attempt, 2)["action"] == "Sleep"
        mem.receive([{"kind": "claim", "created_tick": 2, "sender": "Red_0",
                      "payload": {"proposal": attempt}}])
        assert org.admit_swarm(mem, attempt, 3)["action"] == "Sleep"


@pytest.mark.parametrize("actor", ["Red_0", "Red_1"])
def test_historical_old_and_new_gate_without_rewriting_evidence(gate, actor):
    if not HISTORY.is_dir():
        pytest.skip("Optional local evidence absent; do not download or recreate")
    frames = [json.loads((HISTORY / f"frames/{i:06}.json").read_text()) for i in range(3)]
    rows = [json.loads(s) for s in (HISTORY / "provider-transcripts.jsonl").read_text().splitlines()]
    row = next(r for r in rows[2:4] if r["actor"] == actor)
    view = row["input"]
    proposal = ActionProposal.model_validate(json.loads(row["response"]["message"]["content"])).model_dump()
    original = copy.deepcopy(proposal)
    mem = PrivateMemory(actor, SimpleNamespace(enabled=True, observation_delay=0, stale_after=8))
    for frame in frames[:2]:
        action = next((a for a in frame["actions"] if a["actor"] == actor), None)
        if action:
            mem.history.append(dict(perceived_action(action), belief_epoch=mem.epoch, observed_tick=frame["tick"]))
        mem.observe(frame["observations"][actor], frame["views"][actor], action)
    mem.advance_clock(2)
    mem.receive([m for m in frames[2]["delivery_events"] if m["recipient"] == actor])
    events = [json.loads(s) for s in (HISTORY / "events.jsonl").read_text().splitlines()]
    for event in [e for e in events if e["type"] == "intel_delivery" and e["tick"] == 2 and e["recipient"] == actor]:
        records = []
        for eid in event["evidence_ids"]:
            data = {}
            for rec in view["beliefs"]["history"]:
                if rec["evidence_id"] == eid and rec["source"] == "verified_peer_report" and rec["received_tick"] == 2:
                    data.setdefault(rec["host"], {})[rec["field"]] = rec["value"]
            records.append({"evidence_id": eid, "actor": event["origin"], "tick": int(eid.split(":")[1]), "data": data})
        mem.accepted_peer_evidence.update(event["evidence_ids"])
        mem.report(event["address_fragment"], event["evidence_ids"], event["origin"], 2, records)
    old_visible = {r["evidence_id"] for r in mem.research_evidence} | set(mem.evidence_ids())
    assert not set(proposal["basis_evidence_ids"]) <= old_visible
    admitted, rejection = gate(mem, proposal)
    assert rejection is None and admitted == original == proposal
    peer = "Red_1" if actor == "Red_0" else "Red_0"
    good = "Red_1:1:3" if peer == "Red_1" else "Red_0:1:2"
    unrelated = "Red_1:0:1" if peer == "Red_1" else "Red_0:0:0"
    assert mem.reported_hosts["10.0.20.162"]["evidence_ids"] == [good]
    assert unrelated not in mem.reported_hosts["10.0.20.162"]["evidence_ids"]
    assert gate(mem, dict(proposal, basis_evidence_ids=[good]))[1] is None
    canonical = next(p for p in row["candidate_projection"]["canonical_candidates"]["/eligible_candidates"]
                     if p["action"] == proposal["action"] and p["target"] == proposal["target"])
    assert canonical in candidates(mem) and gate(mem, canonical)[1] is None
    assert mem.view["sessions"] == view["native"]["sessions"]
    assert mem.view["scan_cache"] == view["native"]["scan_cache"]
    assert mem.view.get("possessed_tokens", []) == view["native"].get("possessed_tokens", [])
    assert next(a for a in frames[2]["actions"] if a["actor"] == actor)["valid"] is False
    print(f"{actor}: old=reject, new=visibility-admit, target-proof={good}, unrelated={unrelated}")


def test_real_swarm_worker_gate_accepts_delivered_address_only_record(swarm):
    run, requests, state = swarm
    eid = "Red_0:0:address"
    def choose(view):
        if view["actor"] == "Red_1" and any(eid in m["evidence_ids"] for m in view["inbox"]):
            return {"action": "DiscoverNetworkServices", "target": "10.0.0.2", "session": 0,
                    "source_host": "owned", "basis_evidence_ids": [eid]}
        return {"action": "Sleep"}
    state["choose"] = choose
    async def check():
        try:
            await run.initialize()
            delta = {"actor": "Red_0", "evidence_id": eid, "tick": 0,
                     "data": {"10.0.0.2": {"Interface": [{"IP Address": "10.0.0.2"}]}}}
            run.engine.registry[eid] = copy.deepcopy(delta)
            run.memory["Red_0"].observe(delta, run.memory["Red_0"].view)
            for _ in range(4):
                await run.advance()
            action = next(a for a in run.frames[-1]["actions"] if a["actor"] == "Red_1")
            assert action["valid"] and action["submitted"] and action["proposal"]["basis_evidence_ids"] == [eid]
            assert eid in run.memory["Red_1"].citation_evidence_ids()
            assert eid not in run.memory["Red_1"].evidence_ids()
            assert not any(r["evidence_id"] == eid for r in run.memory["Red_1"].research_evidence)
        finally:
            await run.stop()
        assert run.engine.closed
    asyncio.run(asyncio.wait_for(check(), 5))
