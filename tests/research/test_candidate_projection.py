"""Reversible request projection; mocks and saved qualification evidence only."""
import asyncio
import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.app.policies import key
from backend.app.providers import Cognition, ContextExceeded, project_candidate_input
from packages.contracts.models import ActionProposal, CognitionConfig
from tests.research.test_ollama_context_policy import transport

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_ROOTS = (".local/llm-e2e-acceptance", ".local/hierarchy-llm-pilot", ".local/swarm-llm-pilot")


def saved_contexts():
    """No new observations are generated; optional local evidence stays read-only."""
    result = []
    for root in EVIDENCE_ROOTS:
        for path in sorted((ROOT / root).rglob("provider-transcripts.jsonl")):
            for index, line in enumerate(path.read_text(encoding="utf-8").splitlines()):
                row = json.loads(line)
                result.append((f"{path.parent.name}-request-{index}-{row['role']}", row["input"]))
        for path in sorted((ROOT / root).glob("*/runs/*/frames/*.json")):
            frame = json.loads(path.read_text(encoding="utf-8"))
            for actor, view in frame.get("private_views", {}).items():
                result.append((f"{path.parents[1].name}-frame-{frame['tick']}-{actor}", view))
    return result


SAVED = saved_contexts()


def at_pointer(value, pointer):
    if pointer in ("", "/"):
        return value
    for part in pointer.lstrip("/").split("/"):
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value


def assert_roundtrip(view):
    original = copy.deepcopy(view)
    projected, audit = project_candidate_input(view)
    assert view == original
    assert projected == project_candidate_input(view)[0]  # Deterministic, not mutating.
    if audit:
        assert audit["version"] == "candidate_defaults_v1"
        restored = copy.deepcopy(projected)
        for pointer, canonical in audit["canonical_candidates"].items():
            packed = at_pointer(projected, pointer)
            assert len(packed) == len(at_pointer(original, pointer)) == len(canonical)
            decoded = [ActionProposal.model_validate(p).model_dump() for p in packed]
            assert decoded == canonical == [ActionProposal.model_validate(p).model_dump()
                                           for p in at_pointer(original, pointer)]
            assert [key(p) for p in decoded] == [key(p) for p in canonical]
            assert [key(p) for p in packed] == [key(p) for p in canonical]
            assert all(p["session"] == c["session"] for p, c in zip(packed, canonical))
            at_pointer(restored, "/".join(pointer.split("/")[:-1]))[pointer.split("/")[-1]] = copy.deepcopy(
                at_pointer(original, pointer))
        assert restored == original  # All non-candidate data, including peer messages, identical.
    else:
        assert projected == original
    return projected, audit


@pytest.mark.parametrize("label,view", SAVED, ids=[s[0] for s in SAVED])
def test_all_saved_candidates_roundtrip_in_order_without_losing_context(label, view):
    assert_roundtrip(view)


def test_identity_parameters_citations_and_multiplicity_for_all_action_families():
    examples = [
        {"action": "Sleep"},
        *[{"action": action, "target": "fixture-host", "source_host": "owned"}
          for action in ("InspectArtifacts", "DiscoverNetworkServices", "DiscoverRemoteSystems",
                         "PrivilegeEscalate", "EstablishPivot", "ExploitRemoteService")],
        *[{"action": "Probe", "target": "fixture-host", "source_host": "owned", "probe": probe, "port": port}
          for probe, port in (("connectivity", 22), ("service_behavior", 80), ("auth_policy", 22))],
        *[{"action": "AttemptAccess", "target": "fixture-host", "source_host": "owned", "method": method,
           **({"token_ref": "opaque-fixture-token"} if method == "credential_login" else {})}
          for method in ("web_rfi", "ssh_weak_auth", "credential_login")],
    ]
    candidates = [ActionProposal(**p, session=session, basis_evidence_ids=["Red_0:0:1", "Red_1:1:2", "Red_1:1:2"],
                                 rationale="Preserve this nonempty rationale").model_dump()
                  for session in (0, 7) for p in examples]
    candidates.append(copy.deepcopy(candidates[1]))  # Deliberate duplicate stays a duplicate.
    view = {"eligible_candidates": candidates,
            "inbox": [{"kind": "claim", "sender": "Red_1", "recipient": "Red_0",
                       "created_tick": 1, "due_tick": 2, "resolved_tick": 2,
                       "evidence_ids": ["Red_1:1:2"], "payload": {"proposal": candidates[-1]}}],
            "history": candidates, "native": {"sessions": [{"id": 7, "hostname": "owned"}]},
            "unrelated": {"candidates": candidates}}
    projected, _ = assert_roundtrip(view)
    assert projected["inbox"] == view["inbox"] and projected["history"] == candidates
    assert projected["unrelated"] == view["unrelated"]


@pytest.mark.parametrize("architecture,role", [("swarm", "worker"), ("hierarchy", "worker"),
                                               ("hierarchy", "coordinator")])
def test_shared_provider_records_exact_wire_input_and_original_candidates(tmp_path, monkeypatch, architecture, role):
    candidate = ActionProposal(action="InspectArtifacts", target="owned", source_host="owned").model_dump()
    view = {"actor": "Red_0", "workers": ["Red_0"], "mission": {"architecture": architecture},
            "eligible_candidates": [candidate, copy.deepcopy(candidate)],
            "delivered_reports": [{"sender": "Red_0", "status": "delivered", "resolved_tick": 2,
                "evidence_ids": ["Red_0:0:0"], "payload": {"candidates": [candidate]}}]}
    original = copy.deepcopy(view)
    raw = '{"action":"Sleep"}' if role == "worker" else '{"Red_0":null}'
    requests = transport(monkeypatch, [raw])
    cfg = CognitionConfig(provider="ollama", model="fixture", timeout_seconds=180, max_team_tokens=60000,
                          max_context_bytes=128000, ollama_num_ctx=24576)
    cognition = Cognition(cfg, tmp_path / "transcript.jsonl")
    if role == "worker":
        asyncio.run(cognition.worker("Red_0", view, {"action": "Sleep"}))
    else:
        asyncio.run(cognition.coordinator(view, {}))
    assert view == original and cognition.calls == 1 and cognition.used == 14
    row = json.loads(cognition.path.read_text())
    assert row["input"] == json.loads(requests[0]["messages"][1]["content"])
    assert row["candidate_projection"]["canonical_candidates"]["/eligible_candidates"] == [candidate, candidate]
    assert row["input"]["eligible_candidates"][0] == {
        "action": "InspectArtifacts", "target": "owned", "source_host": "owned", "session": 0}
    assert requests[0]["options"] == {"temperature": 0, "num_predict": 512, "num_ctx": 24576}
    assert requests[0]["think"] is False and requests[0]["truncate"] is False and requests[0]["shift"] is False
    if role == "worker":
        assert requests[0]["format"] == ActionProposal.model_json_schema()
    # The audit copy is outside the model message, not hidden context.
    assert "candidate_projection" not in row["input"]
    if role == "coordinator":
        packed = row["input"]["delivered_reports"][0]["payload"]["candidates"][0]
        assert ActionProposal.model_validate(packed).model_dump() == candidate
        assert row["input"]["delivered_reports"][0]["evidence_ids"] == ["Red_0:0:0"]


def test_projection_is_idempotent_and_response_schema_remains_strict():
    view = {"eligible_candidates": [ActionProposal(action="Sleep").model_dump()]}
    first, audit = project_candidate_input(view)
    assert project_candidate_input(first) == (first, audit)
    with pytest.raises(ValidationError):
        ActionProposal.model_validate({"action": "INVENTED"})
    with pytest.raises(ValidationError):
        ActionProposal.model_validate({"action": "AttemptAccess", "target": "fixture-host", "method": "credential_login"})


def test_repair_keeps_projection_and_private_context_without_extra_retries(tmp_path, monkeypatch):
    candidate = ActionProposal(action="InspectArtifacts", target="owned", source_host="owned").model_dump()
    view = {"eligible_candidates": [candidate], "inbox": [{"kind": "claim", "evidence_ids": ["peer:0:1"]}]}
    requests = transport(monkeypatch, ['invalid JSON', '{"action":"Sleep"}'])
    cfg = CognitionConfig(provider="ollama", model="fixture", max_context_bytes=128000, ollama_num_ctx=24576)
    cognition = Cognition(cfg, tmp_path / "repair.jsonl")
    asyncio.run(cognition.worker("Red_0", view, {"action": "Sleep"}))
    rows = [json.loads(s) for s in cognition.path.read_text().splitlines()]
    assert cognition.calls == len(requests) == 2 and cognition.actor_usage["Red_0"]["repair_calls"] == 1
    assert rows[0]["candidate_projection"] == rows[1]["candidate_projection"]
    assert rows[0]["input"]["inbox"] == rows[1]["input"]["inbox"] == view["inbox"]
    assert rows[0]["input"]["eligible_candidates"] == rows[1]["input"]["eligible_candidates"]


def test_saved_swarm_overflow_projection_fits_only_with_tiny_headroom(tmp_path, monkeypatch):
    path = ROOT / ".local/swarm-llm-pilot/b299fbd629b146ffbfd76586b93d5849/runs/750695a662144351a70b92e69b947eb0/provider-transcripts.jsonl"
    if not path.exists():
        pytest.skip("Optional historical local qualification artifact")
    row = [json.loads(s) for s in path.read_text().splitlines()][-1]
    original = row["input"]
    projected, _ = assert_roundtrip(original)
    encode = lambda value: json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
    assert len(encode(original)) == 20759 and len(encode(projected)) == 19444
    system, schema = row["request"]["messages"][0]["content"], row["request"]["format"]
    estimate = len(system.encode()) + len(encode(projected)) + len(json.dumps(schema).encode()) + 512 + 1024
    assert estimate == 24422 and 24576 - estimate == 154
    # The guard still rejects modest growth before dispatch, without discarding
    # history/evidence to rescue this almost-full request.
    larger = copy.deepcopy(original)
    larger["private_growth_fixture"] = "x" * 200
    requests = transport(monkeypatch, [])
    cognition = Cognition(CognitionConfig(provider="ollama", model="fixture", max_context_bytes=128000,
                         ollama_num_ctx=24576, max_team_tokens=60000), tmp_path / "overflow.jsonl")
    with pytest.raises(ContextExceeded, match="no provider request dispatched"):
        asyncio.run(cognition.complete("worker", "Red_0", larger, schema, {"action": "Sleep"}))
    assert not requests and cognition.calls == cognition.used == 0
    saved = json.loads(cognition.path.read_text())
    assert saved["dispatched"] is False and saved["input"]["private_growth_fixture"] == "x" * 200
    assert saved["candidate_projection"]["canonical_candidates"]["/eligible_candidates"] == original["eligible_candidates"]


def test_swarm_lineage_verifies_projection_without_accepting_tampered_canonical_audit(tmp_path, monkeypatch):
    from tools.run_swarm_llm_pilot import SwarmCognition, pilot_config, verified_reply
    candidate = ActionProposal(action="InspectArtifacts", target="owned", source_host="owned").model_dump()
    view = {"eligible_candidates": [candidate]}
    requests = transport(monkeypatch, [json.dumps(candidate)])
    # Supply complete provider metadata to the shared mocked transport.
    import httpx
    base = httpx.AsyncClient
    class Client(base):
        async def post(self, url, **kwargs):
            response = await super().post(url, **kwargs)
            body = response.json()
            body.update(model="qwen3.5:4b", done=True, done_reason="stop", total_duration=10)
            return httpx.Response(200, request=response.request, json=body)
    monkeypatch.setattr(httpx, "AsyncClient", Client)
    cognition = SwarmCognition(pilot_config().cognition, tmp_path / "lineage.jsonl")
    asyncio.run(cognition.worker("Red_0", view, {"action": "Sleep"}))
    rows = [json.loads(s) for s in cognition.path.read_text().splitlines()]
    decision = cognition.decisions[0]
    assert verified_reply(decision, rows)
    rows[0]["candidate_projection"]["canonical_candidates"]["/eligible_candidates"][0]["session"] = 99
    assert not verified_reply(decision, rows)
    assert len(requests) == 1


def test_historical_unprojected_swarm_decisions_still_verify_read_only():
    from tools.run_swarm_llm_pilot import verified_reply
    directory = ROOT / ".local/swarm-llm-pilot/b299fbd629b146ffbfd76586b93d5849/runs/750695a662144351a70b92e69b947eb0"
    if not directory.exists():
        pytest.skip("Optional historical local qualification artifact")
    result = json.loads((directory / "swarm-pilot-result.json").read_text())
    rows = [json.loads(s) for s in (directory / "provider-transcripts.jsonl").read_text().splitlines()]
    assert all("candidate_projection" not in r for r in rows)
    assert all(verified_reply(d, rows) for d in result["validated_decisions"])


def test_scripted_provider_never_applies_model_projection(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Scripted policies must retain their canonical input/fallback behavior")
    monkeypatch.setattr("backend.app.providers.project_candidate_input", forbidden)
    cognition = Cognition(CognitionConfig(provider="scripted"), tmp_path / "unused.jsonl")
    fallback = {"action": "Sleep"}
    result = asyncio.run(cognition.complete("worker", "Red_0", {}, {}, fallback))
    assert result is fallback and cognition.calls == cognition.used == 0
    assert not cognition.path.exists()
