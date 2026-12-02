"""Offline recipient provenance and saved decisions; no model or engine calls."""
import copy
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.app.citation_diagnostics import VERSION, diagnose_citations
from backend.app.knowledge import PrivateMemory
from backend.app.research_metrics import reduce_research
from packages.contracts.models import ActionProposal
from packages.contracts.research_catalog import PUBLIC_CATALOG
from tests.research.test_evidence_citation_contract import gate

ROOT = Path(__file__).resolve().parents[2]
HISTORY = ROOT / (".local/swarm-llm-pilot/97f43d26635e4f12a0c3ad2fda6cfac4/"
                  "runs/3b50a7fc62294dc7817986a3aa2571a4")


def memory():
    mem = PrivateMemory("Red_0", SimpleNamespace(enabled=True, observation_delay=0, stale_after=8))
    view = {"actor": "Red_0", "known": {"hostname": ["owned"], "ip_address": ["10.0.0.1", "10.0.0.2"],
            "subnet": ["10.0.0.0/24"]}, "sessions": [{"id": 0, "hostname": "owned", "active": True,
            "controller": True, "privileged": False}], "scan_cache": {"0": {}},
            "pending_action": None, "catalog": PUBLIC_CATALOG, "possessed_tokens": []}
    mem.observe({"actor": "Red_0", "evidence_id": "Red_0:0:0", "tick": 0,
                 "data": {"owned": {"System info": {"Hostname": "owned"},
                 "Interface": [{"IP Address": "10.0.0.1", "Subnet": "10.0.0.0/24"}]}}}, view)
    mem.advance_clock(2)
    return mem


def peer(mem, data=None, eid="Red_1:1:1", *, accepted=True):
    data = data if data is not None else {"10.0.0.2": {"Interface": [{"IP Address": "10.0.0.2"}]}}
    if accepted:
        mem.accepted_peer_evidence.add(eid)
    mem.report(data, [eid], "Red_1", 2,
               [{"actor": "Red_1", "evidence_id": eid, "tick": 1, "data": data}])
    return eid


def proposal(ids=(), **changes):
    return ActionProposal.model_validate({"action": "DiscoverNetworkServices", "target": "10.0.0.2",
        "source_host": "owned", "basis_evidence_ids": list(ids), **changes}).model_dump()


def retained_state(mem):
    return copy.deepcopy({"observations": mem.observations, "peer_records": mem.peer_citation_records,
        "accepted": mem.accepted_peer_evidence, "view": mem.view, "inbox": mem.inbox,
        "hosts": mem.hosts, "reported_hosts": mem.reported_hosts, "research": mem.research_evidence,
        "ledger": vars(mem.ledger), "citation_ids": mem.citation_evidence_ids(),
        "forwarding_ids": mem.evidence_ids()})


def test_address_support_is_not_service_or_vulnerability_knowledge():
    mem = memory(); eid = peer(mem)
    c = diagnose_citations(proposal([eid]), mem)["citations"][0]
    assert c["authorized"] and c["attribution"] == "consistent"
    assert (c["observed_tick"], c["received_tick"], c["age_ticks"]) == (1, 2, 1)
    assert c["support"] == "direct_target_support"
    assert c["supported_facts"] == ["observed_address_or_subnet"]
    assert c["observed_service_ports"] == [] and c["probe_responses"] == []


def test_multi_host_record_preserves_every_binding():
    mem = memory(); eid = peer(mem, {h: {"Interface": [{"IP Address": h}]} for h in ["10.0.0.2", "10.0.0.3"]})
    for target in ["10.0.0.2", "10.0.0.3"]:
        c = diagnose_citations(proposal([eid], target=target), mem)["citations"][0]
        assert c["relevance"]["target"] == "related"
        assert c["bound_hosts"] == ["10.0.0.2", "10.0.0.3"]
    assert diagnose_citations(proposal([eid], target="other"), mem)["citations"][0]["support"] == "unrelated"


def test_shared_subnet_is_not_host_identity_but_explicit_subnet_target_is_supported():
    mem = memory()
    eid = peer(mem, {"neighbour": {"System info": {"Hostname": "neighbour"},
        "Interface": [{"IP Address": "10.0.0.2", "Subnet": "10.0.0.0/24"}]}})
    own = diagnose_citations(proposal(["Red_0:0:0"]), mem)["citations"][0]
    assert own["relevance"]["target"] == "unrelated"
    assert own["support"] == "source_only"
    remote = diagnose_citations(proposal([eid], target="neighbour"), mem)["citations"][0]
    assert remote["support"] == "direct_target_support"
    subnet = diagnose_citations(proposal([eid], action="DiscoverRemoteSystems", target="10.0.0.0/24"), mem)["citations"][0]
    assert subnet["support"] == "direct_target_support"


def test_merged_peer_host_fields_are_not_assigned_to_the_wrong_reference():
    mem = memory(); address = peer(mem)
    service = peer(mem, {"10.0.0.2": {"Processes": [{"Connections": [{"local_port": 80}]}]}}, eid="Red_1:1:2")
    report = diagnose_citations(proposal([address, service]), mem)
    assert report["citations"][0]["observed_service_ports"] == []
    assert report["citations"][1]["observed_service_ports"] == [80]


def test_structured_artifact_lead_supports_address_without_inventing_services():
    mem = memory(); eid = peer(mem, {"archive": {"Research evidence": [{"kind": "artifact",
        "leads": [{"hostname": "next", "address": "10.0.0.2"}, {"hostname": "other", "address": "10.0.0.3"}]}]}})
    for target in ("10.0.0.2", "10.0.0.3"):
        c = diagnose_citations(proposal([eid], target=target), mem)["citations"][0]
        assert c["supported_facts"] == ["artifact_target_lead"]
        assert c["support"] == "direct_target_support" and c["observed_service_ports"] == []


def test_non_temporal_peer_metadata_does_not_recover_content_from_merged_hosts():
    mem = PrivateMemory("Red_0"); mem.advance_clock(2); eid = peer(mem)
    c = diagnose_citations(proposal([eid]), mem)["citations"][0]
    assert c["authorized"] and c["relevance"]["target"] == "related"
    assert c["stale"] is None and not c["detail_available"]
    assert c["support"] == "insufficient_evidence"


def test_delayed_own_observation_is_unknown_until_actual_receipt():
    mem = memory(); mem.channel.delay = 2
    eid = "Red_0:3:1"
    mem.observe({"actor": "Red_0", "evidence_id": eid, "tick": 3,
                 "data": {"10.0.0.2": {"Interface": [{"IP Address": "10.0.0.2"}]}}}, copy.deepcopy(mem.view))
    assert not diagnose_citations(proposal([eid]), mem)["citations"][0]["authorized"]
    mem.observe({"actor": "Red_0", "evidence_id": "Red_0:5:2", "tick": 5, "data": {}}, copy.deepcopy(mem.view))
    c = diagnose_citations(proposal([eid]), mem)["citations"][0]
    assert c["authorized"] and (c["observed_tick"], c["received_tick"], c["age_ticks"]) == (3, 5, 2)


def test_registry_metadata_mismatch_is_not_authorized_even_if_gate_visible():
    mem = memory(); eid = peer(mem)
    c = diagnose_citations(proposal([eid]), mem, registry={eid: {"actor": "Red_1", "tick": 0}})["citations"][0]
    assert c["gate_visible"] and not c["authorized"]
    assert c["reference_status"] == "invalid_provenance"


def test_empty_mixed_and_duplicate_citations_keep_explicit_denominators():
    mem = memory(); eid = peer(mem)
    empty = diagnose_citations(proposal(), mem)
    assert empty["empty_citations"] and empty["citations"] == []
    assert empty["citation_occurrences"] == empty["unique_citation_count"] == 0
    assert empty["visible_peer_evidence_ids"] == [eid]
    mixed = diagnose_citations(proposal([eid, "Red_0:0:0", "fabricated", eid]), mem)
    assert [r["evidence_id"] for r in mixed["citations"]] == [eid, "Red_0:0:0", "fabricated", eid]
    assert [r["support"] for r in mixed["citations"]] == ["direct_target_support", "source_only", "insufficient_evidence", "direct_target_support"]
    assert (mixed["citation_occurrences"], mixed["unique_citation_count"]) == (4, 3)
    assert mixed["cited_visible_peer_ids"] == [eid]


@pytest.mark.parametrize("mode", ["unknown", "inbox", "registry", "unaccepted", "future", "wrong_origin", "missing_content"])
def test_unauthorized_references_never_supply_support(mode):
    mem = memory(); eid = "Red_1:1:1"; registry = None
    if mode == "inbox":
        mem.receive([{"evidence_ids": [eid], "status": "pending"}])
    elif mode == "registry":
        registry = {eid: {"actor": "Red_1", "tick": 1, "data": {"secret": {"Interface": [{"IP Address": "10.0.0.2"}]}}}}
    elif mode in ("unaccepted", "future", "wrong_origin", "missing_content"):
        peer(mem, accepted=mode != "unaccepted")
        if mode == "future":
            mem.peer_citation_records[eid]["received_tick"] = 3
        elif mode == "wrong_origin":
            mem.peer_citation_records[eid]["origin"] = "Red_2"
        elif mode == "missing_content":
            mem.ledger.history = []
    result = diagnose_citations(proposal([eid]), mem, registry=registry)
    c = result["citations"][0]
    if mode == "missing_content":
        assert c["authorized"] and c["relevance"]["target"] == "related"
        assert not c["detail_available"] and c["support"] == "insufficient_evidence"
    else:
        assert not c["authorized"] and c["support"] == "insufficient_evidence"
        assert c["bound_hosts"] == [] and c["observed_service_ports"] == []
    assert "secret" not in json.dumps(result)
    if mode == "unknown": assert c["reference_status"] == "unknown_or_forged"
    if mode in ("registry", "inbox", "unaccepted"): assert c["reference_status"] == "undelivered_or_unaccepted"
    if mode == "future": assert c["timing"] == "not_yet_received"
    if mode == "wrong_origin": assert c["attribution"] == "inconsistent"


def test_registry_cannot_turn_hidden_content_into_visible_support():
    mem = memory(); eid = "Red_1:1:1"
    first = {eid: {"actor": "Red_1", "tick": 1, "data": {"target": {"secret": "A"}}}}
    second = copy.deepcopy(first); second[eid]["data"] = {"other": {"secret": "B"}}
    assert diagnose_citations(proposal([eid]), mem, registry=first) == diagnose_citations(proposal([eid]), mem, registry=second)


@pytest.mark.parametrize("source,port,expected", [("owned", 80, "related"), ("other", 80, "unrelated"), ("owned", 22, "unrelated")])
def test_method_relevance_requires_the_recorded_source_and_probe_port(source, port, expected):
    mem = memory(); eid = peer(mem, {"10.0.0.2": {"Research evidence": [{"kind": "probe", "probe": "service_behavior",
        "source_host": source, "port": port, "response": "external_import_refused"}]}})
    report = diagnose_citations(proposal([eid], action="AttemptAccess", method="web_rfi"), mem)
    assert report["citations"][0]["relevance"]["method_or_probe"] == expected
    assert report["citations"][0]["probe_responses"] == ["external_import_refused"]
    assert report["justification_sufficiency"] == "not_established_by_this_structural_diagnostic"


@pytest.mark.parametrize("scope,expected", [("10.0.0.2", "related"), ("wrong-host", "unrelated"), (None, "insufficient")])
def test_credential_claim_is_not_possession_or_proof_of_validity(scope, expected):
    mem = memory(); eid = peer(mem, {"archive": {"Research evidence": [{"kind": "artifact",
        "token_ref": "test-token", "claimed_scope": scope}]}})
    report = diagnose_citations(proposal([eid], action="AttemptAccess", method="credential_login", token_ref="test-token"), mem)
    assert report["citations"][0]["relevance"]["credential"] == expected
    assert report["credential_possessed_in_own_view"] is False
    assert mem.view["possessed_tokens"] == []


def test_stale_conflicting_records_keep_original_times_and_are_not_declared_false():
    mem = memory(); eid = peer(mem, {"10.0.0.2": {"Research evidence": [{"kind": "probe", "probe": "service_behavior",
        "source_host": "owned", "port": 80, "response": "external_import_accepted"}]}})
    mem.observe({"actor": "Red_0", "evidence_id": "Red_0:2:2", "tick": 2,
                 "data": {"10.0.0.2": {"Research evidence": [{"kind": "probe", "probe": "service_behavior",
                 "source_host": "owned", "port": 80, "response": "external_import_refused"}]}}}, copy.deepcopy(mem.view))
    mem.advance_clock(10)
    c = diagnose_citations(proposal([eid], action="AttemptAccess", method="web_rfi"), mem)["citations"][0]
    assert c["authorized"] and c["stale"] and c["age_ticks"] == 9
    assert (c["observed_tick"], c["received_tick"]) == (1, 2)
    assert c["conflicting_hosts"] == ["10.0.0.2"]
    assert c["probe_responses"] == ["external_import_accepted"]


def test_diagnostic_is_deterministic_and_cannot_change_admission_or_permissions(gate):
    mem = memory(); eid = peer(mem)
    p = proposal([eid]); before = retained_state(mem); original = copy.deepcopy(p)
    admitted_before = gate(mem, p)
    first = diagnose_citations(p, mem)
    assert first == diagnose_citations(p, mem)
    assert json.loads(json.dumps(first)) == first and first["diagnostic_version"] == VERSION
    assert first["admission_effect"] == "none" and not first["causal_influence_established"]
    assert retained_state(mem) == before and p == original
    assert gate(mem, p) == admitted_before and admitted_before[1] is None
    assert gate(mem, proposal(["fabricated"]))[1] is not None


@pytest.fixture(scope="module")
def saved():
    if not HISTORY.exists():
        pytest.skip("Optional saved Swarm 97f43d26/3b50a7fc evidence absent; do not generate or download")
    files = [p for p in HISTORY.rglob('*') if p.is_file()]
    before = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    frames = [json.loads((HISTORY / f"frames/{t:06}.json").read_text()) for t in range(3)]
    rows = [json.loads(x) for x in (HISTORY / "provider-transcripts.jsonl").read_text().splitlines()]
    events = [json.loads(x) for x in (HISTORY / "events.jsonl").read_text().splitlines()]
    registry = {o['evidence_id']: o for f in frames for o in f['observations'].values()}
    yield frames, rows, events, registry
    assert before == {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}


def restored_memory(saved, index):
    frames, rows, events, registry = saved
    row = rows[index]; actor = row['actor']; tick = 1 if index < 2 else 2
    mem = PrivateMemory(actor, SimpleNamespace(enabled=True, observation_delay=0, stale_after=8))
    for frame in frames[:tick]:
        action = next((a for a in frame['actions'] if a['actor'] == actor), None)
        mem.observe(frame['observations'][actor], frame['views'][actor], action)
    mem.advance_clock(tick)
    mem.receive([m for m in frames[tick].get('delivery_events', []) if m['recipient'] == actor])
    for event in events:
        if event['type'] != 'intel_delivery' or event['recipient'] != actor or event['tick'] > tick:
            continue
        records = []
        for eid in event['evidence_ids']:
            data = {}
            for r in row['input']['beliefs']['history']:
                if r['evidence_id'] == eid and r['source'] == 'verified_peer_report' and r['received_tick'] == event['tick']:
                    data.setdefault(r['host'], {})[r['field']] = r['value']
            records.append({'actor': event['origin'], 'evidence_id': eid, 'tick': registry[eid]['tick'], 'data': data})
        mem.accepted_peer_evidence.update(event['evidence_ids'])
        mem.report(event['address_fragment'], event['evidence_ids'], event['origin'], event['tick'], records)
    return mem


@pytest.mark.parametrize('index', range(4))
def test_successful_saved_swarm_decisions_have_reproducible_offline_receipts(saved, index):
    _, rows, _, registry = saved
    mem = restored_memory(saved, index)
    p = ActionProposal.model_validate_json(rows[index]['response']['message']['content']).model_dump()
    result = diagnose_citations(p, mem, registry=registry)
    assert all(c['authorized'] for c in result['citations'])
    assert result == diagnose_citations(p, mem, registry=registry)
    assert len(result['visible_peer_evidence_ids']) == (0 if index < 2 else 2)
    if index == 2:
        c = result['citations'][0]
        assert c['evidence_id'] == 'Red_1:0:1' and c['relevance']['target'] == 'unrelated'
        assert c['support'] == 'source_only'
        assert result['target_related_visible_peer_ids'] == ['Red_1:1:3']
    if index == 3:
        assert result['citations'][0]['origin'] == 'Red_1'  # Own observed address.
        assert result['citations'][0]['support'] == 'direct_target_support'
        assert result['cited_visible_peer_ids'] == []


def test_saved_related_peer_reference_and_post_action_lookahead_are_distinct(saved):
    _, rows, _, registry = saved
    mem = restored_memory(saved, 2)
    p = ActionProposal.model_validate_json(rows[2]['response']['message']['content']).model_dump()
    p['basis_evidence_ids'] = ['Red_1:1:3']  # Counterfactual diagnostic, not a new model decision.
    c = diagnose_citations(p, mem, registry=registry)['citations'][0]
    assert c['support'] == 'direct_target_support' and c['observed_service_ports'] == []
    p['basis_evidence_ids'] = ['Red_0:2:4']  # Same clock tick but observed AFTER this decision.
    c = diagnose_citations(p, mem, registry=registry)['citations'][0]
    assert not c['authorized'] and c['support'] == 'insufficient_evidence'


def test_original_metric_scope_and_historical_qualification_are_unchanged(saved):
    frames, rows, _, registry = saved
    before = reduce_research(frames, 8, 'qualification_early_stop')
    reports = [diagnose_citations(ActionProposal.model_validate_json(row['response']['message']['content']).model_dump(),
                                 restored_memory(saved, i), registry=registry) for i, row in enumerate(rows)]
    assert before == reduce_research(frames, 8, 'qualification_early_stop')
    assert before['research_formula_version'] == 'research_metrics_v1.1' and before['peer_evidence_uses'] == 0
    assert sum(len(r['cited_visible_peer_ids']) for r in reports) == 1
    assert not frames[-1]['score']['mission_success']
    result = json.loads((HISTORY / 'swarm-pilot-result.json').read_text())
    assert result['outcome'] == 'FULL_SWARM_MECHANISM_QUALIFICATION'
