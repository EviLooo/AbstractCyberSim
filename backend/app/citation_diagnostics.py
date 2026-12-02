"""Researcher-only, deterministic citation diagnostics; never an admission gate.

Call with recipient PrivateMemory at decision time, BEFORE applying the action.
Only retained own observations / accepted recipient projections supply content.
An optional researcher observation registry distinguishes unseen from unknown IDs;
its private content is NEVER used to establish recipient-visible support.
No I/O, model, engine, clock, mutation, or existing metric redefinition occurs.
"""
import copy
import hashlib
import json

VERSION = "citation_diagnostics_v1"
TREATMENT = "qwen_organizational_guidance_v1"


def _aliases(host, fields):
    result = {host}
    name = fields.get("System info", {}).get("Hostname")
    if name:
        result.add(str(name))
    for interface in fields.get("Interface", []):
        result.update(str(interface[k]) for k in ("IP Address",) if k in interface)
    return result


def _target_aliases(proposal, memory):
    result = {proposal["target"]} if proposal.get("target") else set()
    # Alias resolution uses only this recipient's retained public facts.
    groups = [_aliases(h, v["fields"]) for collection in (memory.hosts, memory.reported_hosts)
              for h, v in collection.items()]
    for _ in groups:
        previous = set(result)
        for group in groups:
            if group & result:
                result |= group
        if result == previous:
            break
    return result


def _record(memory, eid):
    own = [o for o in memory.observations if o["evidence_id"] == eid]
    if own:
        # Engine IDs are unique. Do not silently combine different observations.
        o = own[0]
        return {"origin": o.get("actor", memory.actor), "observed_tick": o["tick"],
                "received_tick": o.get("received_tick", o["tick"]),
                "hosts": sorted(h for h, f in o["data"].items() if isinstance(f, dict)),
                "data": {h: copy.deepcopy(f) for h, f in o["data"].items() if isinstance(f, dict)},
                "provenance_consistent": o.get("actor", memory.actor) == memory.actor
                    and all(o == other for other in own)}
    peer = memory.peer_citation_records.get(eid)
    if peer is None:
        return None
    data = {}
    # Never attribute merged reported_hosts fields to every ID on that host.
    # Non-temporal memories may retain binding metadata only; say so explicitly.
    for r in memory.ledger.history if memory.temporal else []:
        if (r["evidence_id"] == eid and r["source"] == "verified_peer_report"
                and r["origin"] == peer["origin"] and r["host"] in peer["hosts"]
                and r["observed_tick"] == peer["observed_tick"]
                and r["received_tick"] == peer["received_tick"]):
            data.setdefault(r["host"], {})[r["field"]] = copy.deepcopy(r["value"])
    return dict(peer, data=data, provenance_consistent=True)


def _relevance(proposal, record, targets):
    source, method, token = (proposal.get(k) for k in ("source_host", "method", "token_ref"))
    target_related = bool(set(record["hosts"]) & targets)
    source_related = source in record["hosts"] if source else False
    source_mismatch = method_mismatch = credential_mismatch = False
    method_related = credential_related = False
    facts, ports, responses = set(), set(), set()
    expected_probe = {"web_rfi": ("service_behavior", 80),
                      "ssh_weak_auth": ("auth_policy", 22),
                      "credential_login": ("auth_policy", 22)}.get(method)
    if proposal.get("action") == "Probe":
        expected_probe = (proposal.get("probe"), proposal.get("port"))
    for host, fields in record["data"].items():
        aliases = _aliases(host, fields)
        # Shared subnet membership is not host identity. Only an explicitly
        # subnet-targeted decision may use a recorded subnet as target support.
        local_target = bool(aliases & targets) or any(
            i.get("Subnet") == proposal.get("target")
            for i in fields.get("Interface", []) if "/" in str(proposal.get("target", "")))
        target_related |= local_target
        source_related |= bool(source and source in aliases)
        if local_target and fields.get("Interface"):
            facts.add("observed_address_or_subnet")
        if local_target and fields.get("System info"):
            facts.add("observed_host_identity")
        if local_target:
            for process in fields.get("Processes", []):
                ports.update(c["local_port"] for c in process.get("Connections", [])
                             if type(c.get("local_port")) is int)
        for item in fields.get("Research evidence", []):
            leads = item.get("leads", []) + ([item["lead"]] if item.get("lead") else [])
            if any({lead.get("address"), lead.get("hostname")} & targets for lead in leads):
                target_related = True
                facts.add("artifact_target_lead")
            if local_target and item.get("kind") == "probe":
                facts.add("recorded_probe_response")
                responses.add(str(item.get("response", "unknown")))
                actual_source = item.get("source_host")
                source_related |= bool(source and actual_source == source)
                source_mismatch |= bool(source and actual_source and actual_source != source)
                if expected_probe:
                    matches = (item.get("probe"), item.get("port")) == expected_probe
                    # A probe from another source does not establish this source's condition.
                    method_related |= matches and bool(source) and actual_source == source
                    method_mismatch |= not matches or bool(source and actual_source and actual_source != source)
            if token and item.get("kind") == "artifact" and item.get("token_ref") == token:
                facts.add("observed_token_reference")
                scope = item.get("claimed_scope")
                if scope in targets:
                    credential_related = target_related = True
                    facts.add("claimed_credential_scope_matches_target")
                elif scope:
                    credential_mismatch = True
    def status(related, mismatch, applicable):
        return "not_applicable" if not applicable else "related" if related else "unrelated" if mismatch else "insufficient"
    target = "not_applicable" if not targets else "related" if target_related else "unrelated" if record["hosts"] else "insufficient"
    if target == "related":
        support = "direct_target_support" if facts or ports else "insufficient_evidence"
    else:
        support = "source_only" if source_related else "unrelated" if record["hosts"] else "insufficient_evidence"
    return {"relevance": {"target": target,
            "source": status(source_related, source_mismatch or bool(record["hosts"]), bool(source)),
            "method_or_probe": status(method_related, method_mismatch, bool(expected_probe)),
            "credential": status(credential_related, credential_mismatch, bool(token))},
            "support": support, "supported_facts": sorted(facts),
            "observed_service_ports": sorted(ports), "probe_responses": sorted(responses)}


def _citation(eid, proposal, memory, registry, targets, visible):
    record = _record(memory, eid)
    registered = registry.get(eid) if registry is not None else None
    origin = record["origin"] if record else registered.get("actor") if registered else None
    observed = record["observed_tick"] if record else registered.get("tick") if registered else None
    received = record["received_tick"] if record else None
    attribution = "unknown" if origin is None else "consistent" if eid.split(":", 1)[0] == origin else "inconsistent"
    if record and not record["provenance_consistent"]:
        attribution = "inconsistent"
    if registered and record and (registered.get("actor") != origin or registered.get("tick") != observed):
        attribution = "inconsistent"
    timing = "unknown"
    if type(observed) is int and type(received) is int:
        timing = ("invalid" if observed < 0 or received < observed else
                  "not_yet_received" if received > memory.tick else "available_at_decision")
    elif type(observed) is int and observed > memory.tick:
        timing = "not_yet_observed"
    authorized = eid in visible and attribution == "consistent" and timing == "available_at_decision"
    status = ("authorized" if authorized else "invalid_provenance" if attribution == "inconsistent"
              else "not_yet_received" if timing in ("not_yet_received", "not_yet_observed")
              else "invalid_timing" if timing == "invalid"
              else "missing_source_record" if eid in visible and record is None
              else "undelivered_or_unaccepted" if record or registered or any(
                  eid in m.get("evidence_ids", []) for m in memory.inbox)
              else "unknown_or_forged")
    # Hidden/global record contents and unauthorized projections never supply support.
    scope = _relevance(proposal, record, targets) if authorized else {
        "relevance": dict.fromkeys(("target", "source", "method_or_probe", "credential"), "insufficient"),
        "support": "insufficient_evidence", "supported_facts": [],
        "observed_service_ports": [], "probe_responses": []}
    age = memory.tick - observed if authorized else None
    conflicts, superseded = set(), set()
    if authorized and memory.temporal:
        for r in memory.ledger.snapshot(memory.tick)["records"]:
            if r["evidence_id"] == eid and r["conflict"]:
                conflicts.add(r["host"])
        for r in memory.ledger.history:
            if r.get("contradicts") == eid:
                superseded.add(r["evidence_id"])
            if r["evidence_id"] == eid and r.get("contradicts"):
                conflicts.add(r["host"])
    return {"evidence_id": eid, "gate_visible": eid in visible, "authorized": authorized,
            "reference_status": status, "origin": origin, "attribution": attribution,
            "observed_tick": observed, "received_tick": received, "timing": timing,
            "age_ticks": age, "stale": age >= memory.ledger.stale_after if age is not None and memory.temporal else None,
            "conflicting_hosts": sorted(conflicts), "superseded_by": sorted(superseded),
            "bound_hosts": sorted(record["hosts"]) if authorized else [],
            "detail_available": bool(record["data"]) if authorized else False, **scope}


def diagnose_citations(proposal, memory, *, registry=None):
    """Return a JSON-ready v1 receipt for an already parsed model proposal.

    `memory` is trusted recipient state, not a model-supplied memory dictionary.
    `registry`, when supplied, is researcher-only engine observation metadata.
    Unknown IDs cannot be distinguished from intentional forgery without external
    provenance. Host/port/probe/scope facts never establish exploit success,
    current token validity, native possession, optimality or rationale entailment.
    """
    targets = _target_aliases(proposal, memory)
    visible = set(memory.citation_evidence_ids())
    ids = list(proposal.get("basis_evidence_ids", []))
    citations = [_citation(eid, proposal, memory, registry, targets, visible) for eid in ids]
    peers = [_citation(eid, proposal, memory, registry, targets, visible)
             for eid in sorted(visible) if eid.split(":", 1)[0] != memory.actor]
    peers = [r for r in peers if r["authorized"]]
    receipt = {"diagnostic_version": VERSION, "treatment_id": TREATMENT,
        "actor": memory.actor, "decision_tick": memory.tick,
        "proposal": copy.deepcopy(proposal), "empty_citations": not ids,
        "citation_occurrences": len(ids), "unique_citation_count": len(set(ids)),
        "citations": citations,
        "visible_peer_evidence_ids": [r["evidence_id"] for r in peers],
        "target_related_visible_peer_ids": [r["evidence_id"] for r in peers if r["relevance"]["target"] == "related"],
        "cited_visible_peer_ids": sorted({r["evidence_id"] for r in citations
            if r["authorized"] and r["origin"] != memory.actor}),
        "credential_possessed_in_own_view": proposal.get("token_ref") in memory.view.get("possessed_tokens", [])
            if proposal.get("token_ref") else None,
        "admission_effect": "none", "causal_influence_established": False,
        "justification_sufficiency": "not_established_by_this_structural_diagnostic"}
    receipt["diagnostic_sha256"] = hashlib.sha256(json.dumps(receipt, sort_keys=True,
        ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    return receipt
