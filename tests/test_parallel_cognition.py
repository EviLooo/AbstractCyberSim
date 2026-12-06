import asyncio
import json
import httpx
import pytest
from backend.app.providers import Cognition, BudgetExceeded
from backend.app.context import expand_context
from packages.contracts.models import CognitionConfig


def test_bounded_concurrent_workers_keep_order_and_accounting(tmp_path, monkeypatch):
    active = 0
    peak = 0
    calls = []
    async def post(client, url, **kwargs):
        nonlocal active, peak
        view = expand_context(json.loads(kwargs["json"]["input"]))
        calls.append(view)
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.02 if view["actor"] == "Red_0" else 0.005)
        active -= 1
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "status": "completed", "output": [{"type": "message", "content": [
                {"type": "output_text", "text": '{"action":"Sleep"}'}]}],
            "usage": {"input_tokens": 10, "output_tokens": 4}})
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    monkeypatch.setenv("OPENAI_API_KEY", "fixture")
    cognition = Cognition(CognitionConfig(provider="openai",model="gpt-6-luna",
        worker_parallelism=2,max_team_tokens=1000000),tmp_path/"transcript.jsonl")
    requests = [(f"Red_{i}",{"actor":f"Red_{i}","budget":{"remaining_team_tokens":1000000}},
                 {"action":"Sleep"}) for i in range(4)]
    results = asyncio.run(cognition.workers(requests))
    assert peak == 2 and active == 0
    assert list(results) == [r[0] for r in requests]
    assert cognition.calls == 4 and cognition.used == 56
    assert cognition._reserved_tokens == 0
    assert len({v["budget"]["remaining_team_tokens"] for v in calls}) == 1


def test_concurrent_reservations_prevent_overbooking(tmp_path, monkeypatch):
    dispatched = []
    async def post(client,url,**kwargs):
        assert cognition.used+cognition._reserved_tokens <= cognition.config.max_team_tokens
        dispatched.append(url)
        await asyncio.sleep(0.02)
        return httpx.Response(200,request=httpx.Request("POST",url),json={
            "status":"completed","output":[{"type":"message","content":[
                {"type":"output_text","text":'{"action":"Sleep"}'}]}],
            "usage":{"input_tokens":10,"output_tokens":4}})
    monkeypatch.setattr(httpx.AsyncClient,"post",post)
    monkeypatch.setenv("OPENAI_API_KEY","fixture")
    cfg=CognitionConfig(provider="openai",model="gpt-6-luna",max_team_tokens=1000000)
    cognition=Cognition(cfg,tmp_path/"transcript.jsonl")
    # Probe the exact reservation with a mocked single request.
    asyncio.run(cognition.worker("Red_0",{},{"action":"Sleep"}))
    reservation=json.loads(cognition.path.read_text())["reserved_tokens"]
    cfg.max_team_tokens=reservation+100
    cognition=Cognition(cfg,tmp_path/"batch.jsonl")
    dispatched.clear()
    async def check():
        result = await cognition.workers([(f"Red_{i}",{},{"action":"Sleep"}) for i in range(4)])
        assert len(result)==4 and len(dispatched)==4
        assert cognition.used==56 and cognition._reserved_tokens==0
    asyncio.run(check())
    cfg.max_team_tokens=reservation+5
    cognition=Cognition(cfg,tmp_path/"exhausted.jsonl")
    dispatched.clear()
    async def exhausted():
        with pytest.raises(BudgetExceeded):
            await cognition.workers([(f"Red_{i}",{},{"action":"Sleep"}) for i in range(4)])
        assert len(dispatched)==1
        assert cognition._reserved_tokens==0 and cognition.used==14
    asyncio.run(exhausted())


def test_cancellation_joins_calls_and_charges_unknown_usage(tmp_path,monkeypatch):
    entered=asyncio.Event()
    async def post(client,url,**kwargs):
        entered.set()
        await asyncio.Future()
    monkeypatch.setattr(httpx.AsyncClient,"post",post)
    monkeypatch.setenv("OPENAI_API_KEY","fixture")
    cognition=Cognition(CognitionConfig(provider="openai",model="gpt-6-luna",
        max_team_tokens=1000000),tmp_path/"transcript.jsonl")
    async def check():
        batch=asyncio.create_task(cognition.workers([("Red_0",{},{"action":"Sleep"})]))
        await entered.wait()
        batch.cancel()
        with pytest.raises(asyncio.CancelledError):
            await batch
        assert cognition.unknown_usage==1 and cognition.used>0
        assert cognition._reserved_tokens==0
    asyncio.run(check())

@pytest.mark.engine
@pytest.mark.parametrize("architecture", ["swarm", "hierarchy"])
def test_parallel_native_tick_freezes_worker_budget(tmp_path,monkeypatch,architecture):
    from backend.app.runs import RunManager
    from backend.app.storage import Store
    from tests.research.helpers import config
    from packages.contracts.models import EpisodeConfig
    from collections import defaultdict
    seen=defaultdict(list)
    active=0
    peak=0
    async def post(client,url,**kwargs):
        nonlocal active,peak
        assert url.startswith("https://api.openai.com/")
        view=expand_context(json.loads(kwargs["json"]["input"]))
        coordinator=view.get("role")=="coordinator"
        if not coordinator:
            seen[view["beliefs"]["tick"]].append(view["budget"]["remaining_team_tokens"])
            active+=1
            peak=max(peak,active)
        await asyncio.sleep(0.01)
        if not coordinator:
            active-=1
        decision={actor:None for actor in view["workers"]} if coordinator else {"action":"Sleep"}
        return httpx.Response(200,request=httpx.Request("POST",url),json={
            "status":"completed","output":[{"type":"message","content":[
                {"type":"output_text","text":json.dumps(decision)}]}],
            "usage":{"input_tokens":10,"output_tokens":4}})
    monkeypatch.setattr(httpx.AsyncClient,"post",post)
    monkeypatch.setenv("OPENAI_API_KEY","fixture")
    async def check():
        manager=RunManager(Store(tmp_path))
        try:
            data=config(workers=4,architecture=architecture)
            data["cognition"]={"provider":"openai","model":"gpt-6-luna",
                              "max_team_tokens":1000000,"worker_parallelism":4}
            meta=await manager.create(EpisodeConfig.model_validate(data))
            run=manager.get(meta["id"])
            for _ in range(3):
                await run.advance()
            assert run.meta["tick"]==3
            assert peak==4
            assert all(len(budgets)==4 and len(set(budgets))==1 for budgets in seen.values())
            assert run.cognition._reserved_tokens==0
        finally:
            await manager.close()
    asyncio.run(check())
