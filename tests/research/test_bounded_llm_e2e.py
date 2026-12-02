"""Mocked provider checks for the one-episode acceptance harness."""
import asyncio
import json
import time

import httpx
import pytest

from backend.app.providers import BudgetExceeded, InvalidDecision
from backend.app.runs import Run
from packages.contracts.models import CognitionConfig
from tools import run_bounded_llm_e2e as bounded


def mock_http(monkeypatch, choose):
    requests = []

    class Response:
        def __init__(self, content):
            self.content = content

        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"content": self.content}, "done_reason": "stop",
                    "prompt_eval_count": 12, "eval_count": 8}

    class Client:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, json):
            assert url.endswith("/api/chat")
            requests.append(json)
            return Response(choose(json))

    monkeypatch.setattr(httpx, "AsyncClient", Client)
    return requests


@pytest.mark.engine
def test_completed_native_action_stops_with_follow_up_and_closes_engine(tmp_path, monkeypatch):
    requests = mock_http(monkeypatch, lambda request: json.dumps(next(
        candidate for candidate in json.loads(request["messages"][1]["content"])["eligible_candidates"]
        if candidate["action"] == "InspectArtifacts")))
    runs = []

    class RecordingRun(Run):
        def __init__(self, *args):
            super().__init__(*args)
            runs.append(self)

    monkeypatch.setattr(bounded, "Run", RecordingRun)
    result = asyncio.run(bounded.run_bounded(bounded.fixed_config(), tmp_path / "one"))
    completion = result["native_completion"]
    assert result["outcome"] == "SUCCESS"
    assert completion["submitted_tick"] < completion["completed_tick"] <= 8
    assert completion["native_action"]["lifecycle"] == "completed"
    assert completion["native_action"]["proposal"]["action"] == "InspectArtifacts"
    assert completion["joint_execution"]["phase"] == "joint"
    assert completion["validated_decision"]["validation"] == "passed"
    assert completion["follow_up_private_view"]
    assert len(result["tick_actions"]) == completion["completed_tick"]
    assert result["tick_actions"][0]["actions"][0]["lifecycle"] == "submitted"
    assert len(requests) == result["provider"]["calls"] == 1
    assert result["provider"]["charged_tokens"] == 20
    assert all(request["think"] is False for request in requests)
    assert runs[0].engine.process is None
    assert (runs[0].directory / "bounded-e2e-result.json").is_file()
    assert "truth" not in json.dumps(result["decisions"])


@pytest.mark.engine
def test_sleep_only_is_inconclusive_at_request_limit(tmp_path, monkeypatch):
    requests = mock_http(monkeypatch, lambda request: '{"action":"Sleep"}')
    result = asyncio.run(bounded.run_bounded(bounded.fixed_config(), tmp_path / "sleep"))
    assert result["outcome"] == "INCONCLUSIVE"
    assert result["reason"] == "provider_request_limit"
    assert result["native_completion"] is None
    assert result["ticks"] == 4
    assert len(requests) == result["provider"]["calls"] == 4


@pytest.mark.engine
def test_invalid_provider_actions_never_reach_native_execution(tmp_path, monkeypatch):
    requests = mock_http(monkeypatch, lambda request: '{"action":"InventedAction","target":"fake"}')
    result = asyncio.run(bounded.run_bounded(bounded.fixed_config(), tmp_path / "invalid"))
    assert result["outcome"] == "FAILURE"
    assert result["reason"] == "invalid_decision"
    assert result["ticks"] == 0
    assert result["native_completion"] is None
    assert len(requests) == result["provider"]["calls"] == 2
    assert all(item["validation"] == "failed" for item in result["decisions"])


def test_request_cap_blocks_format_repair_before_http(tmp_path, monkeypatch):
    requests = mock_http(monkeypatch, lambda request: "not JSON")
    config = bounded.fixed_config().cognition
    cognition = bounded.CappedCognition(config, tmp_path / "transcript.jsonl", limit=1)
    with pytest.raises(BudgetExceeded, match="before dispatch"):
        asyncio.run(cognition.worker("Red_0", {}, {"action": "Sleep"}))
    assert cognition.cap_reached
    assert cognition.calls == len(requests) == 1
    assert "format_repair" not in json.loads(requests[0]["messages"][1]["content"])


def test_acceptance_timeout_reaches_http_and_repair_without_changing_defaults(tmp_path, monkeypatch):
    timeouts, requests = [], []
    responses = iter(['not JSON', '{"action":"Sleep"}'])

    class Client:
        def __init__(self, **kwargs):
            timeouts.append(kwargs["timeout"])

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, json):
            requests.append(json)
            content = next(responses)
            return httpx.Response(200, json={"message": {"content": content},
                "prompt_eval_count": 12, "eval_count": 8}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "AsyncClient", Client)
    config = bounded.fixed_config().cognition
    cognition = bounded.CappedCognition(config, tmp_path / "timeout-override.jsonl")
    result = asyncio.run(cognition.worker("Red_0", {}, {"action": "Sleep"}))
    assert result["action"] == "Sleep"
    assert timeouts == [180, 180] and cognition.calls == len(requests) == 2
    assert CognitionConfig().timeout_seconds == 60
    assert config.model == "qwen3.5:4b" and config.max_output_tokens == 512
    assert all(request["think"] is False for request in requests)
    assert json.loads(requests[1]["messages"][1]["content"])["format_repair"]


def test_four_request_limit_blocks_fifth_repair_request(tmp_path, monkeypatch):
    replies = iter(['{"action":"Sleep"}'] * 3 + ['not JSON'])
    requests = mock_http(monkeypatch, lambda request: next(replies))
    cognition = bounded.CappedCognition(bounded.fixed_config().cognition, tmp_path / "cap.jsonl")

    async def check():
        for _ in range(3):
            await cognition.worker("Red_0", {}, {"action": "Sleep"})
        with pytest.raises(BudgetExceeded, match="before dispatch"):
            await cognition.worker("Red_0", {}, {"action": "Sleep"})

    asyncio.run(check())
    assert len(requests) == cognition.calls == 4 and cognition.cap_reached


def test_timeout_override_preserves_invalid_action_rejection(tmp_path, monkeypatch):
    requests = mock_http(monkeypatch, lambda request: '{"action":"InventedAction"}')
    cognition = bounded.CappedCognition(bounded.fixed_config().cognition, tmp_path / "invalid.jsonl")
    with pytest.raises(InvalidDecision):
        asyncio.run(cognition.worker("Red_0", {}, {"action": "Sleep"}))
    assert len(requests) == cognition.calls == 2


def test_pending_action_is_not_a_native_completion():
    proposal = {"action": "InspectArtifacts", "target": "host"}
    source = {"tick": 1, "proposal": proposal, "decision": {"validation": "passed"},
              "admission": {"valid": True}}
    frame = {"tick": 1, "actions": [{"actor": "Red_0", "proposal": proposal,
              "started_tick": 1, "valid": True, "lifecycle": "submitted", "submitted": True}],
             "execution_trace": [], "private_views": {"Red_0": {}},
             "observations": {"Red_0": {}}}
    assert bounded.native_completion(frame, {("Red_0", 1): source}) is None
    frame["actions"][0]["lifecycle"] = "completed"
    assert bounded.native_completion(frame, {("Red_0", 1): source}) is None
    frame["execution_trace"] = [{"actor": "Red_0", "phase": "joint",
                                  "action": "InspectArtifacts host", "outcome": "UNKNOWN"}]
    assert bounded.native_completion(frame, {("Red_0", 1): source}) is None
    frame["execution_trace"][0]["outcome"] = "FALSE"
    assert bounded.native_completion(frame, {("Red_0", 1): source}) is not None


class FakeRun:
    instances = []

    def __init__(self, config, store):
        self.config = config
        self.store = store
        self.id = "a" * 32
        self.directory = store.path(self.id)
        self.directory.mkdir(parents=True)
        self.meta = {"status": "ready", "tick": 0, "created_at": "fixture",
                     "code_fingerprint": "fixture", "config_hash": "fixture"}
        self.frames = []
        self.memory = {"Red_0": type("Memory", (), {"view": {"pending_action": None}})()}
        self.stopped = False
        self.__class__.instances.append(self)

    async def initialize(self):
        pass

    async def advance(self):
        self.meta["tick"] += 1
        tick = self.meta["tick"]
        self.frames.append({"tick": tick, "actions": [{"actor": "Red_0",
            "proposal": {"action": "Sleep"}, "submitted": False, "valid": True}],
            "execution_trace": [], "private_views": {"Red_0": {}},
            "observations": {"Red_0": {}}})

    async def stop(self):
        self.stopped = True
        self.meta["status"] = "stopped"


def test_mocked_normal_completion_persists_private_evidence(tmp_path, monkeypatch):
    raw = '{"action":"InspectArtifacts","target":"host"}'
    requests = mock_http(monkeypatch, lambda request: raw)

    class CompletionRun(FakeRun):
        async def advance(self):
            self.meta["tick"] += 1
            tick = self.meta["tick"]
            if tick == 1:
                self.proposal = await self.cognition.worker(
                    "Red_0", {"actor": "Red_0", "known_host": "host"}, {"action": "Sleep"})
            self.frames.append({"tick": tick, "actions": [{"actor": "Red_0",
                "proposal": self.proposal, "started_tick": 1, "valid": True,
                "submitted": tick == 1, "lifecycle": "submitted" if tick == 1 else "completed"}],
                "execution_trace": [] if tick == 1 else [{"actor": "Red_0", "phase": "joint",
                    "action": "InspectArtifacts host", "outcome": "FALSE"}],
                "private_views": {"Red_0": {"known_host": "host", "observed_tick": tick}},
                "observations": {"Red_0": {"data": {"host": {"status": "checked"}}}}})

    monkeypatch.setattr(bounded, "Run", CompletionRun)
    result = asyncio.run(bounded.run_bounded(bounded.fixed_config(), tmp_path / "normal"))
    run = CompletionRun.instances[-1]
    saved = json.loads((run.directory / "bounded-e2e-result.json").read_text())
    assert result["outcome"] == saved["outcome"] == "SUCCESS"
    assert result["native_completion"]["joint_execution"]["outcome"] == "FALSE"
    assert saved["native_completion"]["follow_up_private_view"]["observed_tick"] == 2
    assert saved["decisions"][0]["raw_final_content"] == raw
    assert saved["decisions"][0]["validation"] == "passed"
    assert len(requests) == saved["provider"]["calls"] == 1
    assert result["ticks"] == 2 and run.stopped
    assert result["cleanup_status"] == "completed"
    assert saved["deadline_budget_seconds"] == bounded.MAX_SECONDS
    assert saved["elapsed_seconds"] >= 0 and saved["elapsed_includes_persistence"] is False
    assert result["elapsed_includes_persistence"] is True


def test_tick_limit_without_provider_calls(tmp_path, monkeypatch):
    FakeRun.instances.clear()
    monkeypatch.setattr(bounded, "Run", FakeRun)
    result = asyncio.run(bounded.run_bounded(bounded.fixed_config(), tmp_path / "ticks"))
    assert result["outcome"] == "INCONCLUSIVE" and result["reason"] == "tick_limit"
    assert result["ticks"] == 8 and result["provider"]["calls"] == 0
    assert FakeRun.instances[0].stopped


def test_wall_time_cancels_and_cleans_up(tmp_path, monkeypatch):
    FakeRun.instances.clear()

    class SlowRun(FakeRun):
        async def initialize(self):
            await asyncio.sleep(1)

    monkeypatch.setattr(bounded, "Run", SlowRun)
    result = asyncio.run(bounded.run_bounded(bounded.fixed_config(), tmp_path / "timeout",
                                              max_seconds=0.1))
    assert result["outcome"] == "INCONCLUSIVE" and result["reason"] == "wall_time_limit"
    assert result["provider"]["calls"] == 0
    assert SlowRun.instances[-1].stopped
    assert (SlowRun.instances[-1].directory / "bounded-e2e-result.json").is_file()


def test_slow_mock_provider_is_cancelled_at_execution_deadline(tmp_path, monkeypatch):
    requests = []

    class Client:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, json):
            requests.append(json)
            await asyncio.Event().wait()

    class ProviderRun(FakeRun):
        async def advance(self):
            await self.cognition.worker("Red_0", {"actor": "Red_0"}, {"action": "Sleep"})

    monkeypatch.setattr(httpx, "AsyncClient", Client)
    monkeypatch.setattr(bounded, "Run", ProviderRun)
    result = asyncio.run(bounded.run_bounded(bounded.fixed_config(), tmp_path / "slow-provider",
                                              max_seconds=0.15))
    assert result["reason"] == "wall_time_limit" and result["outcome"] == "INCONCLUSIVE"
    assert result["provider"]["calls"] == len(requests) == 1
    assert result["provider"]["unknown_usage_calls"] == 1
    assert result["decisions"][0]["provider_error"] == "cancelled_unknown_outcome"
    assert ProviderRun.instances[-1].stopped


def test_timeout_during_step_cleans_up(tmp_path, monkeypatch):
    class SlowStepRun(FakeRun):
        async def advance(self):
            await asyncio.sleep(1)

    monkeypatch.setattr(bounded, "Run", SlowStepRun)
    result = asyncio.run(bounded.run_bounded(bounded.fixed_config(), tmp_path / "slow-step",
                                              max_seconds=0.15))
    assert result["reason"] == "wall_time_limit" and result["ticks"] == 0
    assert result["cleanup_status"] == "completed"
    assert SlowStepRun.instances[-1].stopped


def test_early_engine_timeout_is_a_technical_failure(tmp_path, monkeypatch):
    class EngineTimeoutRun(FakeRun):
        async def advance(self):
            raise TimeoutError("Mock engine RPC timed out before the wall deadline")

    monkeypatch.setattr(bounded, "Run", EngineTimeoutRun)
    result = asyncio.run(bounded.run_bounded(bounded.fixed_config(), tmp_path / "engine-timeout",
                                              max_seconds=1))
    assert result["outcome"] == "FAILURE" and result["reason"] == "runtime_timeout"
    assert "Mock engine RPC" in result["error"]
    assert EngineTimeoutRun.instances[-1].stopped


def test_delayed_engine_cleanup_sends_kill(tmp_path, monkeypatch):
    class Process:
        returncode = None
        killed = False

        def kill(self):
            self.killed = True

        async def wait(self):
            await asyncio.Event().wait()

    class SlowCleanupRun(FakeRun):
        def __init__(self, *args):
            super().__init__(*args)
            self.engine = type("Engine", (), {"process": Process()})()

        async def stop(self):
            await asyncio.sleep(1)

    monkeypatch.setattr(bounded, "Run", SlowCleanupRun)
    result = asyncio.run(bounded.run_bounded(bounded.fixed_config(), tmp_path / "slow-cleanup",
                                              max_seconds=0.15))
    assert result["cleanup_status"].startswith("timed_out:kill_sent")
    assert SlowCleanupRun.instances[-1].engine.process.killed
    assert result["outcome"] == "INCONCLUSIVE"


def test_delayed_evidence_write_is_reported_as_overrun(tmp_path, monkeypatch):
    original = bounded.Store.write_json

    def slow_write(self, path, value):
        if path.name == "bounded-e2e-result.json":
            time.sleep(0.12)
        return original(self, path, value)

    monkeypatch.setattr(bounded, "Run", FakeRun)
    monkeypatch.setattr(bounded.Store, "write_json", slow_write)
    result = asyncio.run(bounded.run_bounded(bounded.fixed_config(), tmp_path / "slow-evidence",
                                              max_seconds=0.1))
    assert result["outcome"] == "FAILURE" and result["reason"] == "wall_budget_overrun"
    saved = json.loads((FakeRun.instances[-1].directory / "bounded-e2e-result.json").read_text())
    assert saved["reason"] == "wall_budget_overrun"
    assert saved["prior_reason"] == "tick_limit"


def test_external_cancellation_also_cleans_up(tmp_path, monkeypatch):
    entered = None

    class WaitingRun(FakeRun):
        async def initialize(self):
            entered.set()
            await asyncio.Event().wait()

    monkeypatch.setattr(bounded, "Run", WaitingRun)

    async def check():
        nonlocal entered
        entered = asyncio.Event()
        task = asyncio.create_task(bounded.run_bounded(
            bounded.fixed_config(), tmp_path / "cancelled"))
        await entered.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(check())
    run = WaitingRun.instances[-1]
    assert run.stopped
    artifact = json.loads((run.directory / "bounded-e2e-result.json").read_text())
    assert artifact["reason"] == "cancelled"
    assert artifact["provider"]["calls"] == 0
