import pytest
import asyncio
import copy
import json
from backend.app.providers import Cognition
from backend.app.evaluation import rejection_counts
from packages.contracts.models import CognitionConfig,ActionProposal


def test_worker_keeps_native_assignment_citations(tmp_path,monkeypatch):
    assigned=ActionProposal(action="InspectArtifacts",session=0,target="entry",
        source_host="entry",basis_evidence_ids=["Red_0:0:0","Red_0:1:4"]).model_dump()
    view={"research_evidence": [],
          "hosts":{"entry":{"evidence_ids":["Red_0:0:0","Red_0:1:4"],
                            "fields":{"note":{"evidence_ids":["forged"]}}}},
          "inbox":[{"kind":"assignment","payload":{"proposal":assigned}}]}
    original=copy.deepcopy(view)
    cognition=Cognition(CognitionConfig(provider="openai",model="fixture"),
                        tmp_path/"transcript.jsonl")
    async def complete(*args,**kwargs):
        return dict(copy.deepcopy(assigned),
                    basis_evidence_ids=assigned["basis_evidence_ids"]+["forged","tok-invalid","Red_9:99:99"])
    monkeypatch.setattr(cognition,"complete",complete)
    result=asyncio.run(cognition.worker("Red_0",view,assigned))
    assert result==assigned
    assert view==original


def test_gate_metrics_include_historical_frames_without_double_counting():
    def action(reason,submitted=False,stage=None,valid=False):
        row={"proposal":{"action":"InspectArtifacts"},"valid":valid,
             "submitted":submitted,"rejection":reason}
        if stage:row["gate_rejection"]=stage
        return row
    frames=[{"actions":[]},{"actions":[
        action("Hierarchy worker action does not match a locally eligible delivered assignment"),
        action("Target/service evidence has not been delivered to this worker"),
        action("native rule failed",submitted=True),
        action(None,submitted=True,valid=True),
        action("tagged rejection",submitted=True,stage="organization")]}]
    counts=rejection_counts(frames)
    assert counts["organization_rejections"]==2
    assert counts["private_evidence_rejections"]==1
    assert counts["gate_rejections"]==3
    assert counts["decision_attempts"]==5
    assert counts["rejected_decisions_total"]==4

@pytest.mark.engine
def test_hierarchy_pipeline_preserves_assigned_native_ids(tmp_path,monkeypatch):
    from backend.app.runs import RunManager
    from backend.app.storage import Store
    from packages.contracts.models import EpisodeConfig
    from tests.research.helpers import config
    async def complete(self,role,actor,view,schema,fallback):
        if role=="worker":
            return copy.deepcopy(view["suggested_action"])
        return {report["sender"]:ActionProposal(
            action="InspectArtifacts",session=0,target="contractor_network_subnet_user_host_0",
            source_host="contractor_network_subnet_user_host_0",
            basis_evidence_ids=report["evidence_ids"][:2]).model_dump()
            for report in view["delivered_reports"]}
    monkeypatch.setattr(Cognition,"complete",complete)
    async def check():
        manager=RunManager(Store(tmp_path))
        try:
            data=config(workers=4,architecture="hierarchy")
            data["cognition"]={"provider":"openai","model":"fixture","max_team_tokens":1000000}
            meta=await manager.create(EpisodeConfig.model_validate(data))
            run=manager.get(meta["id"])
            for _ in range(5):
                await run.advance()
            assert run.meta["metrics"]["organization_rejections"]==0
            inspected={a["actor"] for frame in run.frames for a in frame["actions"]
                if a.get("lifecycle")=="completed" and a["proposal"]["action"]=="InspectArtifacts"
                and a["valid"]}
            assert inspected=={"Red_0","Red_1","Red_2","Red_3"}
        finally:
            await manager.close()
    asyncio.run(check())


def test_saved_metrics_backfill_is_additive_and_idempotent(tmp_path):
    from backend.app.storage import Store
    store=Store(tmp_path)
    rid="a"*32
    store.update({"id":rid,"status":"completed","tick":1,
                  "metrics":{"charged_tokens":77,"invalid_actions":0}})
    store.write_json(store.path(rid)/"frames/000000.json",{"actions":[]})
    store.write_json(store.path(rid)/"frames/000001.json",{"actions":[{
        "proposal":{"action":"InspectArtifacts"},"valid":False,"submitted":False,
        "rejection":"Hierarchy worker action does not match a locally eligible delivered assignment"}]})
    store.backfill_gate_metrics()
    first=store.get(rid)["metrics"]
    store.backfill_gate_metrics()
    assert store.get(rid)["metrics"]==first
    assert first["organization_rejections"]==1
    assert first["rejected_decisions_total"]==1
    assert first["charged_tokens"]==77 and first["invalid_actions"]==0
    assert "organization_rejections" in store.csv().splitlines()[0]
