"""Pilot qualification with mocked HTTP only; never contact an installed LLM."""
import asyncio
import json

import httpx
import pytest

from tools import run_hierarchy_llm_pilot as pilot
from backend.app.providers import Cognition, InvalidDecision
from packages.contracts.models import CognitionConfig
from tests.research.test_hierarchy_admission import stale_task
from backend.app.policies import Organization
from packages.contracts.models import EpisodeConfig
from tests.research.helpers import config as research_config
from tests.research.test_bounded_llm_e2e import FakeRun


@pytest.fixture(autouse=True)
def explicit_mock_tokenization(monkeypatch):
    from tests.research.token_counting_fakes import mock_counter
    mock_counter(monkeypatch)


def mock_provider(monkeypatch, mode="normal"):
    captured = []

    class Client:
        def __init__(self, **kwargs):
            assert kwargs["timeout"] == 180

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, **kwargs):
            body = kwargs["json"]
            assert body["model"] == "qwen3.5:4b" and body["think"] is False
            assert body["options"] == {"temperature": 0, "num_predict": 512, "num_ctx": 24576}
            assert body["truncate"] is False and body["shift"] is False
            view = json.loads(body["messages"][1]["content"])
            captured.append(view)
            if view.get("role") == "coordinator":
                decision = {r["sender"]: next((p for p in r["payload"]["candidates"]
                    if p["action"] == "InspectArtifacts"), None)
                    for r in view["delivered_reports"] if not r["payload"].get("pending_action")}
                if mode == "invalid-coordinator":
                    decision = {"Red_7": {"action": "Sleep"}}
            else:
                decision = view["suggested_action"]
                if mode == "unassigned" and view["actor"] == "Red_0" and decision["action"] != "Sleep":
                    decision = next(p for p in view["eligible_candidates"]
                                    if p["action"] == "DiscoverRemoteSystems")
            return httpx.Response(200, request=httpx.Request("POST", url), json={
                "model": "qwen3.5:4b", "message": {"content": json.dumps(decision)},
                "prompt_eval_count": 10, "eval_count": 4})

    monkeypatch.setattr(httpx, "AsyncClient", Client)
    return captured


@pytest.mark.engine
@pytest.mark.parametrize("mode", ["normal", "unassigned", "invalid-coordinator"])
def test_native_pilot_preserves_full_coordinator_lineage(tmp_path, monkeypatch, mode):
    captured = mock_provider(monkeypatch, mode)
    instances = []
    original = pilot.Run

    class RecordingRun(original):
        def __init__(self, *args):
            super().__init__(*args)
            instances.append(self)

    monkeypatch.setattr(pilot, "Run", RecordingRun)
    result = asyncio.run(pilot.run_pilot(pilot.pilot_config(), tmp_path))
    run = instances[0]
    assert run.engine.process is None
    assert run.actors == ["Red_0", "Red_1"]
    assert run.bus.reasoners == ["Red_0", "Red_1", "Coordinator"]
    assert len(captured) == result["provider"]["calls"] <= 12
    assert result["provider"]["charged_tokens"] == len(captured) * 14
    assert result["provider"]["per_actor_usage"]["Coordinator"]["calls"] > 0
    for v in captured:
        text = json.dumps(v)
        assert all(field not in text for field in ('"truth"', '"research_truth"',
            '"condition_variant"', '"credential_variant"', '"witness"'))
        if v.get("role") == "coordinator":
            assert v["tick"] >= 2 and "native" not in v
            assert all(r["status"] == "delivered" and r["resolved_tick"] <= v["tick"]
                       and r["sender"] in run.actors for r in v["delivered_reports"])
    saved = json.loads((run.directory / "hierarchy-pilot-result.json").read_text())
    assert saved["cleanup_status"] == "completed"
    assert saved["source_fingerprint"] and saved["responses"]
    if mode == "normal":
        assert result["outcome"] == "SUCCESS"
        assert result["ticks"] == 4 and len(captured) == 9
        assert set(result["completed_cycles"]) == {"Red_0", "Red_1"}
        for actor, cycle in result["completed_cycles"].items():
            assert cycle["coordinator_decision"]["role"] == "coordinator"
            assert cycle["delivered_assignment"]["recipient"] == actor
            assert cycle["delivered_assignment"]["created_tick"] == 2
            assert cycle["delivered_assignment"]["resolved_tick"] == cycle["submitted_tick"] == 3
            assert cycle["completed_tick"] == 4
            assert cycle["native_action"]["valid"] and cycle["native_action"]["outcome"] == "TRUE"
            assert cycle["follow_up_private_view"] and cycle["follow_up_observation_delta"]
    elif mode == "unassigned":
        assert result["outcome"] == "INCONCLUSIVE" and result["reason"] == "provider_request_limit"
        assert "Red_0" not in result["completed_cycles"]
        assert any(not a["valid"] and "does not match" in a.get("rejection", "")
                   for t in result["tick_records"] for a in t["actions"])
    else:
        assert result["outcome"] == "FAILURE" and result["reason"] == "invalid_decision"
        assert result["ticks"] == 1 and not result["completed_cycles"]


def test_config_is_isolated_and_cli_preview_makes_no_call(monkeypatch, capsys):
    from tools.run_bounded_llm_e2e import fixed_config
    config = pilot.pilot_config()
    assert config.team.architecture == "hierarchy" and config.team.workers == 2
    assert config.cognition.max_team_tokens == 60000
    assert config.cognition.timeout_seconds == 180 and config.scenario.world_seed == 100
    assert config.cognition.ollama_num_ctx == 24576
    assert fixed_config().team.architecture == "independent" and fixed_config().team.workers == 1
    monkeypatch.setattr("sys.argv", ["run_hierarchy_llm_pilot.py"])
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: pytest.fail("No HTTP in preview"))
    pilot.main()
    assert json.loads(capsys.readouterr().out)["status"] == "preview_only"


def test_cancelled_provider_keeps_cost_and_cleans_up(tmp_path, monkeypatch):
    entered = None

    class Client:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, *args, **kwargs):
            entered.set()
            await asyncio.Event().wait()

    class WaitingRun(FakeRun):
        async def initialize(self):
            self.actors = ["Red_0", "Red_1"]

        async def advance(self):
            await self.cognition.worker("Red_0", {}, {"action": "Sleep"})

    monkeypatch.setattr(httpx, "AsyncClient", Client)
    monkeypatch.setattr(pilot, "Run", WaitingRun)

    async def check():
        nonlocal entered
        entered = asyncio.Event()
        task = asyncio.create_task(pilot.run_pilot(pilot.pilot_config(), tmp_path))
        await entered.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(check())
    run = WaitingRun.instances[-1]
    saved = json.loads((run.directory / "hierarchy-pilot-result.json").read_text())
    assert run.stopped and saved["reason"] == "cancelled"
    assert saved["provider"]["calls"] == 1 and saved["provider"]["unknown_usage_calls"] == 1


def test_execution_deadline_and_tick_limit(tmp_path, monkeypatch):
    class EmptyRun(FakeRun):
        async def initialize(self):
            self.actors = ["Red_0", "Red_1"]

    monkeypatch.setattr(pilot, "Run", EmptyRun)
    result = asyncio.run(pilot.run_pilot(pilot.pilot_config(), tmp_path / "ticks"))
    assert result["ticks"] == 8 and result["reason"] == "tick_limit"

    class SlowRun(EmptyRun):
        async def initialize(self):
            await asyncio.sleep(1)

    monkeypatch.setattr(pilot, "Run", SlowRun)
    result = asyncio.run(pilot.run_pilot(pilot.pilot_config(), tmp_path / "timeout", max_seconds=0.1))
    assert result["reason"] == "wall_time_limit" and result["outcome"] == "INCONCLUSIVE"
    assert SlowRun.instances[-1].stopped


def test_actual_failed_assignment_is_explicitly_rejected_without_filling_source(tmp_path, monkeypatch):
    # Reduced regression fixture from the rejected live task; no local evidence
    # file is required to run this test on another checkout.
    host = 'contractor_network_subnet_user_host_0'
    raw = {'Red_0': {'action':'InspectArtifacts', 'session':0, 'target':host}}
    view = {'workers':['Red_0'], 'catalog':{'version':'minimal_access_v1'},
            'delivered_reports':[]}
    assert 'source_host' not in raw['Red_0']
    complete = raw['Red_0'].copy()

    async def mocked_complete(*args):
        return raw

    cognition = Cognition(CognitionConfig(provider='ollama', model='mock-only'), tmp_path/'identity.jsonl')
    monkeypatch.setattr(cognition, 'complete', mocked_complete)
    with pytest.raises(InvalidDecision, match='missing source_host'):
        asyncio.run(cognition.coordinator(view, {}))
    assert raw['Red_0'] == complete  # No assignment manufactured or repaired.


@pytest.mark.parametrize('field,value', [('target','unseen'),('session',99),
    ('source_host','unowned'),('basis_evidence_ids',['never-delivered'])])
def test_ineligible_task_parameters_still_fail_normal_gateway(field, value):
    memory, task = stale_task()
    memory.inbox[-1]['payload']['proposal'] = dict(task, **{field:value})
    organization = Organization(EpisodeConfig.model_validate(research_config(workers=1, architecture='hierarchy')), ['Red_0'])
    assert organization.assigned(memory, 20)['action'] == 'Sleep'


def test_absolute_request_timeout_cancels_slow_mock_and_keeps_ledger(tmp_path, monkeypatch):
    class Client:
        def __init__(self, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            pass
        async def post(self, *args, **kwargs):
            await asyncio.Event().wait()

    monkeypatch.setattr(httpx, 'AsyncClient', Client)
    cfg = pilot.pilot_config().cognition
    cognition = pilot.PilotCognition(cfg, tmp_path/'slow.jsonl')
    # Contract keeps 180 in real configurations; shorten only this unit fixture.
    cfg.timeout_seconds = 0.03
    with pytest.raises(TimeoutError):
        asyncio.run(cognition.worker('Red_0', {}, {'action':'Sleep'}))
    assert cognition.calls == 1 and cognition.unknown_usage == 1
    row = json.loads(cognition.path.read_text())
    assert row['error'] == 'cancelled_unknown_outcome'
