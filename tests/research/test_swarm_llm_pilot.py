"""Bounded Swarm harness verification: fake HTTP, engine and supervision only."""
import asyncio
import copy
import io
import json
import subprocess
from contextlib import asynccontextmanager
from types import SimpleNamespace

import httpx
import pytest

from backend.app.providers import BudgetExceeded, InvalidDecision
from tools import run_swarm_llm_pilot as pilot
from tests.research.test_swarm_mock_qualification import swarm, choose_action


@pytest.fixture
def prepared(swarm, monkeypatch):
    """Reuse the no-network/no-subprocess guards and simulated engine fixture."""
    _, _, _ = swarm
    requests, instances = [], []
    state = {"choose": lambda v: choose_action(v, "InspectArtifacts"),
             "model": pilot.MODEL, "refusal": False, "invalid_json": False,
             "http_timeouts": []}
    original = pilot.Run

    class RecordingRun(original):
        def __init__(self, *args):
            super().__init__(*args)
            instances.append(self)

    class Client:
        def __init__(self, **kwargs):
            state["http_timeouts"].append(kwargs["timeout"])
            assert kwargs["timeout"] == 300

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, **kwargs):
            body = copy.deepcopy(kwargs["json"])
            requests.append(body)
            view = json.loads(body["messages"][1]["content"])
            assert "role" not in view and view["actor"] in ("Red_0", "Red_1")
            decision = state["choose"](view)
            if asyncio.iscoroutine(decision):
                decision = await decision
            return httpx.Response(200, request=httpx.Request("POST", url), json={
                "model": state["model"], "done": True, "done_reason": "stop", "total_duration": 100,
                "message": {"content": "invalid JSON" if state["invalid_json"] else json.dumps(decision),
                            "refusal": state["refusal"]}, "prompt_eval_count": 10, "eval_count": 4})

    monkeypatch.setattr(pilot, "Run", RecordingRun)
    monkeypatch.setattr(httpx, "AsyncClient", Client)
    return state, requests, instances


def run_mock(tmp_path, *, max_seconds=900):
    return asyncio.run(asyncio.wait_for(pilot.run_pilot(pilot.pilot_config(), tmp_path,
        execution_mode="mock", max_seconds=max_seconds), 5))


def test_exact_config_and_preview_cannot_launch(monkeypatch, capsys):
    cfg = pilot.pilot_config()
    assert cfg.team.architecture == "swarm" and cfg.team.workers == 2
    assert cfg.schema_version == "2.0" and cfg.scenario.profile == "enterprise_cc4_research"
    assert cfg.scenario.world_seed == 100 and cfg.scenario.research.recipe == "investigate"
    assert cfg.cognition.provider == "ollama" and cfg.cognition.model == "qwen3.5:4b"
    assert cfg.cognition.temperature == 0 and cfg.cognition.ollama_num_ctx == 24576
    assert cfg.cognition.timeout_seconds == 300 and cfg.cognition.max_output_tokens == 512
    assert cfg.cognition.max_team_tokens == 60000 and cfg.schedule.max_ticks == 8
    monkeypatch.setattr("sys.argv", ["run_swarm_llm_pilot.py", "--keep-awake"])
    def forbidden(*args, **kwargs):
        pytest.fail("Preview cannot perform preflight, inference, supervision or power requests")
    for name in ("Run", "preflight", "supervise"):
        monkeypatch.setattr(pilot, name, forbidden)
    pilot.main()
    assert json.loads(capsys.readouterr().out)["status"] == "preview_only"


def test_swarm_timeout_isolated_from_other_architectures_and_ui():
    from tools.run_hierarchy_llm_pilot import pilot_config as hierarchy_config
    from tools.run_bounded_llm_e2e import fixed_config
    from packages.contracts.models import CognitionConfig
    assert pilot.pilot_config().cognition.timeout_seconds == 300
    assert hierarchy_config().cognition.timeout_seconds == 180
    assert fixed_config().cognition.timeout_seconds == 180
    assert CognitionConfig().timeout_seconds == 60
    # Producing a Swarm configuration never mutates the independent fixture.
    assert fixed_config().cognition.timeout_seconds == 180


def test_preparation_and_repair_share_fixed_execution_deadline(tmp_path, prepared, monkeypatch):
    """Simulated 200s preparation + HTTP; no real waiting, network or engine."""
    from backend.app import providers
    from tools import run_hierarchy_llm_pilot as hierarchy
    from tools import run_bounded_llm_e2e as bounded
    state, requests, _ = prepared
    clock, deadlines, active, preparations = [1000.0], [], [], []

    @asynccontextmanager
    async def timeout_at(deadline):
        deadlines.append(deadline)
        active.append(deadline)
        try:
            yield
        finally:
            active.pop()

    async def count(requests):
        assert active  # Absolute deadline starts BEFORE counting/preparation.
        clock[0] += 200 if not preparations else 10
        preparations.append(clock[0])
        assert clock[0] < active[-1]
        return [{"required_tokens": 2000, "counter_version": "MOCK_ONLY"}]

    def decision(view):
        clock[0] += 60 if len(requests) == 1 else 20
        assert clock[0] < active[-1]
        state["invalid_json"] = len(requests) == 1
        return {"action": "Sleep"}

    monkeypatch.setattr(hierarchy, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    monkeypatch.setattr(bounded, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    monkeypatch.setattr(asyncio, "timeout_at", timeout_at)
    monkeypatch.setattr(providers, "count_requests", count)
    state["choose"] = decision
    cognition = pilot.SwarmCognition(pilot.pilot_config().cognition, tmp_path / "deadline.jsonl")
    cognition.execution_deadline = 1350.0
    result = asyncio.run(cognition.worker("Red_0", {"actor": "Red_0"}, {"action": "Sleep"}))
    assert result["action"] == "Sleep"
    assert deadlines == [1300.0, 1350.0]  # Repair is capped, not 1260+300.
    assert preparations == [1200.0, 1270.0] and clock[0] == 1290.0
    assert cognition.execution_deadline == 1350.0
    assert state["http_timeouts"] == [300, 300] and len(requests) == 2
    assert "format_repair" in json.loads(requests[1]["messages"][1]["content"])
    assert cognition.calls == 2 and cognition.used == 28


@pytest.mark.parametrize("phase", ["token_counting", "http"])
def test_execution_deadline_cancels_before_individual_timeout(tmp_path, prepared, monkeypatch, phase):
    from backend.app import providers
    state, requests, _ = prepared
    released = []

    async def blocked(value):
        try:
            await asyncio.Event().wait()
        finally:
            released.append(phase)

    if phase == "token_counting":
        monkeypatch.setattr(providers, "count_requests", blocked)
    else:
        state["choose"] = blocked
    cognition = pilot.SwarmCognition(pilot.pilot_config().cognition, tmp_path / "cancel.jsonl")

    async def check():
        deadline = asyncio.get_running_loop().time() + .05
        cognition.execution_deadline = deadline
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(cognition.worker("Red_0", {"actor": "Red_0"}, {"action": "Sleep"}), 1)
        assert cognition.execution_deadline == deadline

    asyncio.run(check())
    assert released == [phase] and cognition.config.timeout_seconds == 300
    row = json.loads(cognition.path.read_text())
    if phase == "token_counting":
        assert not requests and cognition.calls == cognition.used == cognition.unknown_usage == 0
        assert row["dispatched"] is False
    else:
        assert len(requests) == cognition.calls == cognition.unknown_usage == 1
        assert state["http_timeouts"] == [300]
        assert row["error"] == "cancelled_unknown_outcome"
        assert row["usage_status"] == "unknown_reserved"
        assert row["charged_tokens"] == row["reserved_tokens"] == cognition.used > 0


def test_fixed_supervisor_cutoff_precedes_late_request_deadline(tmp_path, monkeypatch):
    from tests.research.test_pilot_watchdog import mocked_supervisor
    # A late request starting at 850s cannot keep the child alive until 1150s.
    samples = [(0, 0), (0, 0)] + [(i, i) for i in range(1, 891)]
    events = mocked_supervisor(monkeypatch, samples)
    record = pilot.supervise(["mock-swarm-child"], tmp_path,
        max_seconds=pilot.MAX_SECONDS, evidence_seconds=10, keep_awake=True)
    assert record["status"] == "watchdog_timeout"
    assert record["max_seconds"] == 900 and record["cutoff_seconds"] == 890
    assert record["elapsed_including_suspend_seconds"] == 890 < 850 + 300
    assert "job_terminated" in events and "job_closed" in events
    assert events.index("job_closed") < events.index("power_released")
    assert record["idle_sleep_prevention_released"] is True


def test_full_lineage_is_mock_only_not_live_qualification(tmp_path, prepared):
    _, requests, instances = prepared
    result = run_mock(tmp_path / "fresh")
    run = instances[0]
    assert result["assessment"] == pilot.FULL and result["outcome"] == "MOCK_ONLY"
    assert not result["live_qualified"] and not result["live_qualification_candidate"]
    assert not result["causal_influence_established"]
    assert result["ticks"] == 2 and len(requests) == result["provider"]["calls"] == 4
    assert result["config"]["cognition"]["timeout_seconds"] == 300
    assert result["execution_budget_seconds"] == 880
    assert result["limits"] == {"ticks": 8, "requests_including_repairs": 12,
                                "accounted_tokens": 60000, "wall_seconds_best_effort": 900}
    assert result["provider"]["charged_tokens"] == result["known_tokens"] == 56
    assert result["unknown_reserved_tokens"] == 0 and run.engine.closed
    assert set(result["provider"]["per_actor_usage"]) == {"Red_0", "Red_1"}
    for cycle in result["completed_cycles"].values():
        assert cycle["completed_tick"] == 2 and cycle["native_action"]["lifecycle"] == "completed"
        assert cycle["follow_up_private_view"] and cycle["follow_up_observation_delta"]
        receipt = cycle["peer_receipts"][0]
        assert receipt["message"]["created_tick"] == 1 and receipt["message"]["resolved_tick"] == 2
        request = requests[receipt["receiver_provider_call"] - 1]
        assert receipt["message"] in json.loads(request["messages"][1]["content"])["inbox"]
        assert not receipt["causal_influence_established"]
    assert all(b["think"] is False and b["truncate"] is False and b["shift"] is False
               and b["options"] == {"temperature": 0, "num_predict": 512, "num_ctx": 24576}
               for b in requests)
    saved = json.loads((run.directory / "swarm-pilot-result.json").read_text())
    assert saved["outcome"] == "MOCK_ONLY" and saved["harness_sha256"]
    assert all("NEVER_IN_AGENT_INPUT" not in json.dumps(b) for b in requests)


def test_delayed_claim_requires_later_receiver_request(tmp_path, prepared, monkeypatch):
    config = pilot.pilot_config()
    config.communication.extra_delay = 2
    monkeypatch.setattr(pilot, "pilot_config", lambda: config.model_copy(deep=True))
    result = run_mock(tmp_path / "delay")
    assert result["assessment"] == pilot.FULL and result["ticks"] == 4
    for cycle in result["completed_cycles"].values():
        assert cycle["peer_receipts"][0]["receiver_tick"] == 4
        assert cycle["peer_receipts"][0]["message"]["resolved_tick"] == 4


def test_local_actions_without_peer_visible_decision_are_only_partial(tmp_path, prepared):
    state, _, _ = prepared
    state["choose"] = lambda v: ({"action": "Sleep"} if v["inbox"]
                                else choose_action(v, "InspectArtifacts"))
    result = run_mock(tmp_path / "partial")
    assert result["assessment"] == pilot.PARTIAL and not result["live_qualified"]
    assert result["reason"] == "provider_request_limit" and result["provider"]["calls"] == 12
    assert all(not c["peer_receipts"] for c in result["completed_cycles"].values())


def test_sleep_only_has_no_native_completion(tmp_path, prepared):
    state, _, _ = prepared
    state["choose"] = lambda v: {"action": "Sleep"}
    result = run_mock(tmp_path / "sleep")
    assert result["assessment"] == "INCONCLUSIVE" and not result["completed_cycles"]
    assert result["provider"]["calls"] == 12


@pytest.mark.parametrize("mode", ["wrong_model", "refusal", "invalid_json", "unknown_target"])
def test_unverified_or_invalid_decisions_do_not_qualify(tmp_path, prepared, mode):
    state, requests, instances = prepared
    if mode == "wrong_model":
        state["model"] = "some-other-model"
    elif mode == "refusal":
        state["refusal"] = True
    elif mode == "invalid_json":
        state["invalid_json"] = True
    else:
        state["choose"] = lambda v: {"action": "InspectArtifacts", "target": "unknown"}
    result = run_mock(tmp_path / mode)
    assert not result["live_qualified"] and not result["completed_cycles"]
    if mode in ("wrong_model", "invalid_json"):
        assert result["assessment"] == "FAILURE" and not instances[0].engine.steps
        assert len(requests) == (2 if mode == "invalid_json" else 1)
    if mode == "refusal":
        assert len(requests) == 1 and result["reason"] == "provider_refusal"
    if mode == "unknown_target":
        assert all(p["action"] == "Sleep" for step in instances[0].engine.steps for p in step.values())


def test_context_overflow_fails_before_http(tmp_path, prepared, monkeypatch):
    _, requests, _ = prepared
    original = pilot.Run.initialize
    async def oversized(self):
        await original(self)
        self.memory["Red_0"].inbox.append({"kind": "claim", "sender": "Red_1",
            "created_tick": 0, "payload": {"proposal": {"action": "Sleep"},
                                        "unabridged_test_evidence": "x" * 25000}})
    monkeypatch.setattr(pilot.Run, "initialize", oversized)
    result = run_mock(tmp_path / "oversized")
    assert result["reason"] == "context_limit" and not requests
    assert result["responses"][0]["input"]["inbox"][0]["payload"]["unabridged_test_evidence"] == "x" * 25000


def test_request_cap_includes_format_repairs_and_team_budget(tmp_path, prepared):
    state, requests, _ = prepared
    cognition = pilot.SwarmCognition(pilot.pilot_config().cognition, tmp_path / "cap.jsonl")
    state["choose"] = lambda v: {"action": "Sleep"}
    async def check():
        for _ in range(11):
            await cognition.worker("Red_0", {"actor": "Red_0"}, {"action": "Sleep"})
        state["invalid_json"] = True
        with pytest.raises(BudgetExceeded, match="before dispatch"):
            await cognition.worker("Red_0", {"actor": "Red_0"}, {"action": "Sleep"})
        assert cognition.calls == len(requests) == 12
        other = pilot.SwarmCognition(pilot.pilot_config().cognition, tmp_path / "budget.jsonl")
        other.used = 59999
        with pytest.raises(BudgetExceeded):
            await other.worker("Red_1", {}, {"action": "Sleep"})
        assert other.calls == 0
        with pytest.raises(InvalidDecision, match="No coordinator"):
            await other.coordinator({}, {})
        assert other.calls == 0
    asyncio.run(asyncio.wait_for(check(), 5))


def test_tick_ceiling_with_no_extra_calls_for_busy_workers(tmp_path, prepared, monkeypatch):
    original = pilot.Run.initialize
    async def busy(self):
        await original(self)
        for m in self.memory.values():
            m.view["pending_action"] = {"proposal": {"action": "InspectArtifacts"}}
        # The simulated protocol fixture keeps these actions pending every step.
        for v in self.engine.views.values():
            v["pending_action"] = {"proposal": {"action": "InspectArtifacts"}}
    monkeypatch.setattr(pilot.Run, "initialize", busy)
    result = run_mock(tmp_path / "ticks")
    assert result["ticks"] == 8 and result["reason"] == "tick_limit"
    assert result["provider"]["calls"] == 0 and not result["completed_cycles"]


@pytest.mark.parametrize("cancel", [False, True])
def test_slow_provider_timeout_or_cancel_saves_evidence_and_cleans(tmp_path, prepared, cancel):
    state, requests, instances = prepared
    async def check():
        entered = asyncio.Event()
        async def blocked(view):
            entered.set()
            await asyncio.Event().wait()
        state["choose"] = blocked
        task = asyncio.create_task(pilot.run_pilot(pilot.pilot_config(), tmp_path / "slow",
            execution_mode="mock", max_seconds=3 if not cancel else 900))
        await asyncio.wait_for(entered.wait(), 2)
        if cancel:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(task, 2)
        else:
            result = await asyncio.wait_for(task, 2)
            assert result["reason"] == "wall_time_limit"
        run = instances[0]
        saved = json.loads((run.directory / "swarm-pilot-result.json").read_text())
        assert run.engine.closed and saved["unknown_reserved_tokens"] > 0
        assert len(requests) == 1 and saved["cleanup_status"] == "completed"
        assert not saved["live_qualified"]
    asyncio.run(asyncio.wait_for(check(), 5))


def test_historical_destination_is_never_overwritten(tmp_path, prepared):
    marker = tmp_path / "old.json"
    marker.write_text("keep exactly")
    with pytest.raises(ValueError, match="not fresh"):
        run_mock(tmp_path)
    assert marker.read_text() == "keep exactly" and not prepared[2]


@pytest.mark.parametrize("status", ["child_exited", "SUSPENDED_OR_INTERRUPTED", "watchdog_timeout"])
def test_supervisor_receipt_overrides_child_claim(tmp_path, status):
    path = tmp_path / "runs" / ("a" * 32) / "swarm-pilot-result.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"execution_mode": "live", "outcome": pilot.FULL,
        "assessment": pilot.FULL, "live_qualification_candidate": True, "cleanup_status": "completed"}))
    result = pilot.qualification_receipt(tmp_path, {"status": status, "returncode": 0,
        "deadline_exceeded": False, "idle_sleep_prevention_requested": True,
        "idle_sleep_prevention_released": True})
    assert result["live_qualified"] == (status == "child_exited")
    assert result["outcome"] == (pilot.FULL if status == "child_exited" else status)


def test_mock_result_cannot_be_promoted_by_normal_supervisor(tmp_path):
    path = tmp_path / "runs" / ("b" * 32) / "swarm-pilot-result.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"execution_mode": "mock", "outcome": "MOCK_ONLY",
        "assessment": pilot.FULL, "live_qualification_candidate": False, "cleanup_status": "completed"}))
    result = pilot.qualification_receipt(tmp_path, {"status": "child_exited", "returncode": 0})
    assert not result["live_qualified"] and result["outcome"] == "MOCK_ONLY"


@pytest.fixture
def ready_preflight(tmp_path, monkeypatch):
    monkeypatch.setattr(pilot, "OUTPUT_BASE", tmp_path)
    monkeypatch.setattr(pilot, "available_ram_gb", lambda: 6)
    monkeypatch.setattr(pilot.shutil, "disk_usage", lambda p: SimpleNamespace(free=4 * 2**30))
    monkeypatch.setattr(pilot, "engine_python", lambda p: "engine-python")
    monkeypatch.setattr(pilot, "powershell_executable", lambda: "mock-powershell.exe")
    state = {"branch": "research-workbench", "version": pilot.OLLAMA_VERSION,
             "digest": pilot.MODEL_DIGEST, "processes": [], "dirty": ""}
    def command(args, **kwargs):
        if args[0] == "mock-powershell.exe":
            return json.dumps(state["processes"])
        if args[0] == "engine-python":
            return json.dumps({"python": "3.12.10", "gym": "0.26.2", "numpy": "1.26.4"})
        if "-C" in args:
            return state["dirty"] if "status" in args else pilot.ENGINE_LOCKS["enterprise_cc4_research"]["engine_commit"]
        return state["branch"] if "branch" in args else "ac2c0d23"
    class Client:
        def __init__(self, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def get(self, url):
            data = ({"version": state["version"]} if url.endswith("version") else
                    {"models": [{"name": pilot.MODEL, "digest": state["digest"]}]})
            return httpx.Response(200, request=httpx.Request("GET", url), json=data)
    monkeypatch.setattr(pilot, "read_command", command)
    monkeypatch.setattr(httpx, "Client", Client)
    monkeypatch.delenv("OLLAMA_URL", raising=False)
    return state


@pytest.mark.parametrize("failure", [None, "ram", "disk", "branch", "model", "version", "dirty", "competing", "endpoint"])
def test_preflight_gates_are_read_only_and_fail_closed(tmp_path, monkeypatch, ready_preflight, failure):
    state = ready_preflight
    if failure == "ram":
        monkeypatch.setattr(pilot, "available_ram_gb", lambda: 4.99)
    elif failure == "disk":
        monkeypatch.setattr(pilot.shutil, "disk_usage", lambda p: SimpleNamespace(free=100))
    elif failure == "competing":
        state["processes"] = [{"ProcessId": 999999, "ParentProcessId": 1,
                              "CommandLine": "python run_hierarchy_llm_pilot.py --execute"}]
    elif failure == "endpoint":
        monkeypatch.setenv("OLLAMA_URL", "https://example.invalid")
    elif failure:
        state[{"model": "digest"}.get(failure, failure)] = "wrong"
    if failure:
        with pytest.raises(RuntimeError):
            pilot.preflight(tmp_path / "fresh")
    else:
        record = pilot.preflight(tmp_path / "fresh")
        assert record["RAM_available_GiB"] == 6 and record["competing_pids"] == []
    assert not (tmp_path / "fresh").exists()


@pytest.mark.parametrize("keep_awake", [False, True])
def test_live_entrypoint_delegates_to_mock_supervisor_only(tmp_path, monkeypatch, capsys, keep_awake):
    monkeypatch.setattr(pilot, "OUTPUT_BASE", tmp_path)
    monkeypatch.setattr(pilot, "preflight", lambda root: {"mock_preflight": True})
    seen = []
    def supervisor(command, root, **kwargs):
        seen.append((command, kwargs))
        assert (root / "preflight.json").exists() and not (root / "index.sqlite").exists()
        return {"status": "SUSPENDED_OR_INTERRUPTED", "returncode": 124}
    monkeypatch.setattr(pilot, "supervise", supervisor)
    monkeypatch.setattr("sys.argv", ["run_swarm_llm_pilot.py", "--execute", "--allow-local-model"]
                        + (["--keep-awake"] if keep_awake else []))
    pilot.main()
    assert seen[0][1] == {"max_seconds": 900, "evidence_seconds": 10, "keep_awake": keep_awake}
    assert "--keep-awake" not in seen[0][0]  # Parent owns/releases the request.
    assert not (tmp_path / "active.lock").exists()
    assert json.loads(capsys.readouterr().out)["outcome"] == "SUSPENDED_OR_INTERRUPTED"


def test_preflight_failure_releases_own_lease_but_never_removes_existing_lease(tmp_path, monkeypatch):
    monkeypatch.setattr(pilot, "OUTPUT_BASE", tmp_path)
    monkeypatch.setattr("sys.argv", ["run_swarm_llm_pilot.py", "--execute", "--allow-local-model"])
    def failed(root):
        raise RuntimeError("not ready")
    monkeypatch.setattr(pilot, "preflight", failed)
    with pytest.raises(RuntimeError, match="not ready"):
        pilot.main()
    lock = tmp_path / "active.lock"
    assert not lock.exists()
    lock.write_text("another pilot owns this")
    with pytest.raises(FileExistsError):
        pilot.main()
    assert lock.read_text() == "another pilot owns this"


def test_pending_native_action_cannot_be_counted_as_completed(tmp_path, prepared):
    run_mock(tmp_path / "pending")
    run = prepared[2][0]
    for a in run.frames[-1]["actions"]:
        a.update(lifecycle="in_progress", outcome="IN_PROGRESS", remaining_ticks=1)
    sources, cycles = {}, {}
    pilot.collect_cycles(run, sources, cycles)
    assert sources and not cycles


def test_native_false_is_still_a_completed_integration_cycle(tmp_path, prepared):
    run_mock(tmp_path / "false")
    run = prepared[2][0]
    for a in run.frames[-1]["actions"]:
        a["outcome"] = "FALSE"
    for trace in run.frames[-1]["execution_trace"]:
        trace["outcome"] = "FALSE"
    sources, cycles = {}, {}
    pilot.collect_cycles(run, sources, cycles)
    assert pilot.assess(run, cycles)[0] == pilot.FULL
    assert all(c["native_action"]["outcome"] == "FALSE" for c in cycles.values())


def test_undelivered_or_unrecorded_peer_message_cannot_qualify(tmp_path, prepared):
    run_mock(tmp_path / "visibility")
    run = prepared[2][0]
    rows = pilot.transcript_rows(run.cognition.path)
    decision = run.cognition.decisions[-1]
    assert pilot.peer_receipts(decision, run.cognition.decisions, rows, run.frames, 0)
    frames = copy.deepcopy(run.frames)
    frames[-1]["delivery_events"] = []
    assert not pilot.peer_receipts(decision, run.cognition.decisions, rows, frames, 0)
    # A claimed message whose delivery was earlier than transport permits fails.
    assert not pilot.peer_receipts(decision, run.cognition.decisions, rows, run.frames, 2)


def test_changed_source_stops_supervised_child_before_run(tmp_path, monkeypatch):
    monkeypatch.setattr(pilot, "OUTPUT_BASE", tmp_path)
    root = tmp_path / "fresh"
    root.mkdir()
    (root / "preflight.json").write_text(json.dumps({"source_fingerprint": "changed"}))
    monkeypatch.setattr("sys.stdin", io.StringIO("GO\n"))
    monkeypatch.setattr("sys.argv", ["run_swarm_llm_pilot.py", "--execute", "--allow-local-model",
                                     "--supervised-root", str(root)])
    def forbidden(*a, **k):
        pytest.fail("Changed source must not initialize a Run")
    monkeypatch.setattr(pilot, "Run", forbidden)
    with pytest.raises(RuntimeError, match="Source changed"):
        pilot.main()


def test_failed_supervisor_saves_receipt_and_releases_own_lease(tmp_path, monkeypatch):
    monkeypatch.setattr(pilot, "OUTPUT_BASE", tmp_path)
    monkeypatch.setattr(pilot, "preflight", lambda root: {})
    monkeypatch.setattr("sys.argv", ["run_swarm_llm_pilot.py", "--execute", "--allow-local-model"])
    def failed(*a, **k):
        raise RuntimeError("simulated supervisor failure")
    monkeypatch.setattr(pilot, "supervise", failed)
    with pytest.raises(RuntimeError, match="simulated supervisor"):
        pilot.main()
    saved = json.loads(next(tmp_path.glob("*/qualification-receipt.json")).read_text())
    assert not saved["live_qualified"] and saved["outcome"] == "supervisor_error"
    assert not (tmp_path / "active.lock").exists()


def test_mocked_job_admission_failure_releases_power_request(tmp_path, monkeypatch):
    from tests.research.test_pilot_watchdog import mocked_supervisor
    from tools import pilot_watchdog as watchdog
    events = mocked_supervisor(monkeypatch, [(0, 0), (0, 0)])
    def failed(self, process):
        raise RuntimeError("simulated job assignment failure")
    monkeypatch.setattr(watchdog.KillOnCloseJob, "assign", failed)
    with pytest.raises(RuntimeError, match="job assignment"):
        pilot.supervise(["mock-child"], tmp_path, keep_awake=True)
    assert "power_acquired" in events and "power_released" in events
    assert events.index("job_closed") < events.index("power_released")


@pytest.mark.parametrize("available", ["powershell", "both", "pwsh", "standard", "none"])
def test_powershell_resolution_precedence_and_absolute_fallback(tmp_path, monkeypatch, available):
    windows = tmp_path / "Windows"
    standard = windows / "System32/WindowsPowerShell/v1.0/powershell.exe"
    standard.parent.mkdir(parents=True)
    first, second = tmp_path / "shell path/powershell.exe", tmp_path / "shell path/pwsh.exe"
    first.parent.mkdir()
    mapping = {}
    if available in ("powershell", "both"):
        first.touch()
        mapping["powershell.exe"] = str(first)
    if available in ("pwsh", "both"):
        second.touch()
        mapping["pwsh.exe"] = str(second)
    if available == "standard":
        standard.touch()
    monkeypatch.setattr(pilot.shutil, "which", lambda name: mapping.get(name))
    monkeypatch.setenv("SystemRoot", str(windows))
    if available == "none":
        with pytest.raises(RuntimeError, match="No supported PowerShell executable found"):
            pilot.powershell_executable()
    else:
        expected = first if available in ("powershell", "both") else second if available == "pwsh" else standard
        assert pilot.powershell_executable() == str(expected.resolve())


@pytest.mark.parametrize("output", ["[]", '[{"ProcessId":123,"ParentProcessId":1,"CommandLine":null}]',
                                   '{"ProcessId":123,"ParentProcessId":1,"CommandLine":"python fixture.py"}'])
def test_process_inspection_uses_explicit_executable_without_shell(monkeypatch, output):
    selected = r"C:\PowerShell with spaces\pwsh.exe"
    monkeypatch.setattr(pilot, "powershell_executable", lambda: selected)
    calls = []
    def command(args, **kwargs):
        calls.append((args, kwargs))
        return SimpleNamespace(stdout=output)
    monkeypatch.setattr(pilot.subprocess, "run", command)
    executable, processes = pilot.inspect_python_processes()
    args, kwargs = calls[0]
    assert executable == args[0] == selected and len(calls) == 1
    assert args[1:4] == ["-NoProfile", "-NonInteractive", "-Command"]
    assert '$ErrorActionPreference = "Stop"' in args[4]
    assert "Get-CimInstance Win32_Process" in args[4] and "-InputObject @(" in args[4]
    assert kwargs["check"] is True and kwargs["timeout"] == 20
    assert not kwargs.get("shell", False)
    assert len(processes) == (0 if output == "[]" else 1)


@pytest.mark.parametrize("failure", [FileNotFoundError("missing executable"),
    PermissionError("cannot execute"), subprocess.CalledProcessError(7, ["mock-powershell"]),
    subprocess.TimeoutExpired(["mock-powershell"], 20)])
def test_process_command_failure_is_never_an_empty_process_list(monkeypatch, failure):
    monkeypatch.setattr(pilot, "powershell_executable", lambda: "mock-powershell.exe")
    calls = []
    def command(args):
        calls.append(args)
        raise failure
    monkeypatch.setattr(pilot, "read_command", command)
    with pytest.raises(RuntimeError, match="PowerShell process inspection failed using mock-powershell.exe"):
        pilot.inspect_python_processes()
    assert len(calls) == 1  # No silent fallback/retry after an execution failure.


@pytest.mark.parametrize("output", ["", "not JSON", "null", "42", '["not a process"]',
    '[{"ProcessId":123}]', '[{"ProcessId":true,"ParentProcessId":0,"CommandLine":null}]'])
def test_malformed_process_output_stops_safety_check(monkeypatch, output):
    monkeypatch.setattr(pilot, "powershell_executable", lambda: "mock-powershell.exe")
    monkeypatch.setattr(pilot, "read_command", lambda args: output)
    with pytest.raises(RuntimeError, match="malformed JSON/process records"):
        pilot.inspect_python_processes()


def test_missing_powershell_stops_preflight_before_supervision(tmp_path, monkeypatch, ready_preflight):
    def unavailable():
        raise RuntimeError("No supported PowerShell executable found")
    monkeypatch.setattr(pilot, "powershell_executable", unavailable)
    monkeypatch.setattr("sys.argv", ["run_swarm_llm_pilot.py", "--execute", "--allow-local-model"])
    def forbidden(*args, **kwargs):
        pytest.fail("Failed preflight must not initialize runtime or activate supervision/power")
    monkeypatch.setattr(pilot, "Run", forbidden)
    monkeypatch.setattr(pilot, "supervise", forbidden)
    with pytest.raises(RuntimeError, match="No supported PowerShell executable found"):
        pilot.main()
    assert not (tmp_path / "active.lock").exists()
    assert not list(tmp_path.glob("*/preflight.json"))
