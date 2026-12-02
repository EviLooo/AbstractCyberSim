"""Short native hierarchy acceptance with mocked HTTP; no live model calls."""
import asyncio
import copy
import json
import time

import httpx
import pytest

from backend.app.policies import key
from backend.app.runs import Run
from backend.app.storage import Store
from packages.contracts.models import ActionProposal, EpisodeConfig
from tools.run_bounded_llm_e2e import CappedCognition, fixed_config


@pytest.mark.engine
@pytest.mark.parametrize("deviate", [False, True], ids=["delivered-tasks", "reject-unassigned"])
def test_two_workers_follow_delivered_coordinator_tasks(tmp_path, monkeypatch, deviate):
    """Exercise existing cognition, transport, admission and native completion."""
    requests = []

    class Client:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, **kwargs):
            payload = kwargs["json"]
            assert url.endswith("/api/chat") and payload["think"] is False
            view = json.loads(payload["messages"][1]["content"])
            if view.get("role") == "coordinator":
                decision = {}
                for report in view["delivered_reports"]:
                    if report["payload"].get("pending_action"):
                        continue
                    decision[report["sender"]] = next((p for p in report["payload"]["candidates"]
                        if p["action"] == "InspectArtifacts"), None)
            else:
                decision = view["suggested_action"]
                if deviate and view["actor"] == "Red_0" and decision["action"] != "Sleep":
                    decision = next(p for p in view["eligible_candidates"]
                                    if p["action"] == "DiscoverRemoteSystems")
            requests.append({"input": copy.deepcopy(view), "output": copy.deepcopy(decision)})
            return httpx.Response(200, request=httpx.Request("POST", url), json={
                "model": "mock-only", "message": {"content": json.dumps(decision)},
                "prompt_eval_count": 10, "eval_count": 4})

    # Replace the actual provider transport before constructing or running a Run.
    monkeypatch.setattr(httpx, "AsyncClient", Client)

    async def check():
        data = fixed_config().model_dump()
        data["name"] = "Mocked two-worker hierarchy decision cycle"
        data["team"].update(architecture="hierarchy", workers=2)
        data["cognition"]["model"] = "mock-only"
        run = Run(EpisodeConfig.model_validate(data), Store(tmp_path))
        # 12 is an explicit mock-test ceiling, not authorization for a live pilot.
        run.cognition = CappedCognition(run.config.cognition, run.cognition.path, limit=12)
        started = time.monotonic()
        try:
            async with asyncio.timeout(60):
                await run.initialize()
                for _ in range(8):
                    await run.advance()
                    completed = {a["actor"] for frame in run.frames for a in frame["actions"]
                        if a["valid"] and a.get("lifecycle") == "completed"
                        and a["proposal"]["action"] == "InspectArtifacts"}
                    if completed >= ({"Red_1"} if deviate else {"Red_0", "Red_1"}):
                        break

            leaders = [r for r in requests if r["input"].get("role") == "coordinator"]
            assert leaders and leaders[0]["input"]["tick"] == 2
            reports = leaders[0]["input"]["delivered_reports"]
            assert {m["sender"] for m in reports} == {"Red_0", "Red_1"}
            assert all(m["status"] == "delivered" and m["created_tick"] < m["resolved_tick"]
                       for m in reports)
            for record in requests:
                supplied = json.dumps(record["input"])
                assert all(field not in supplied for field in (
                    '"truth"', '"research_truth"', '"condition_variant"', '"credential_variant"', '"witness"'))
                if record["input"].get("role") == "coordinator":
                    assert "native" not in record["input"]

            cycles = []
            for actor in ("Red_1",) if deviate else ("Red_0", "Red_1"):
                request = next(r for r in requests if r["input"].get("actor") == actor
                               and r["output"]["action"] == "InspectArtifacts")
                proposal = ActionProposal.model_validate(request["output"]).model_dump()
                delivered = [m for m in request["input"]["inbox"] if m["kind"] == "assignment"]
                assert delivered and key(delivered[-1]["payload"]["proposal"]) == key(proposal)
                admission = next((frame, a) for frame in run.frames for a in frame["actions"]
                    if a["actor"] == actor and a.get("submitted") and a["valid"]
                    and a["proposal"] == proposal)
                frame, action = next((frame, a) for frame in run.frames for a in frame["actions"]
                    if a["actor"] == actor and a.get("lifecycle") == "completed" and a["valid"]
                    and a["proposal"] == proposal)
                assert frame["tick"] > admission[0]["tick"] >= delivered[-1]["resolved_tick"]
                native = next(t for t in frame["execution_trace"]
                              if t["actor"] == actor and t["phase"] == "joint")
                assert native["action"].startswith("InspectArtifacts ")
                assert native["outcome"] == action["outcome"] == "TRUE"
                assert actor in frame["observations"] and actor in frame["private_views"]
                cycles.append({"actor": actor, "assignment": delivered[-1],
                    "validated_proposal": proposal, "admission": admission[1],
                    "completed_tick": frame["tick"], "native": native,
                    "observation": frame["observations"][actor],
                    "private_view": frame["private_views"][actor]})

            rejections = [a for f in run.frames for a in f["actions"]
                          if a["actor"] == "Red_0" and not a["valid"] and a.get("rejection")]
            if deviate:
                assert rejections and "does not match" in rejections[0]["rejection"]
                assert not any(a["actor"] == "Red_0" and a["valid"]
                    and a["proposal"]["action"] != "Sleep" for f in run.frames for a in f["actions"])
                assert not any(t["actor"] == "Red_0" and t["phase"] == "joint"
                    and not t["action"].startswith("Sleep") for f in run.frames for t in f.get("execution_trace", []))
            else:
                assert not rejections
            assert run.cognition.calls == len(requests) <= 12
            assert run.cognition.used == len(requests) * 14
            assert run.meta["tick"] <= 8 and not run.meta["manual_intervention"]
            run.store.write_json(run.directory / "hierarchy-cycle-result.json", {
                "scope": "mocked provider with native CC4; no live LLM qualification",
                "case": "reject-unassigned" if deviate else "delivered-tasks",
                "config": run.config.model_dump(), "source_fingerprint": run.meta["code_fingerprint"],
                "ticks": run.meta["tick"], "provider": run.cognition.summary(),
                "requests": requests, "completed_cycles": cycles, "rejections": rejections,
                "elapsed_seconds": time.monotonic() - started})
        finally:
            await run.stop()
        assert run.engine.process is None

    asyncio.run(check())
