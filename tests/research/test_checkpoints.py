from tests.research.helpers import checkpoint_copy_for_test
"""Local native/scripted checkpoint checks. No live providers are permitted."""
import asyncio
import json

import httpx
import pytest

from backend.app.runs import RunManager
from backend.app.storage import Store
from packages.contracts.models import EpisodeConfig
from tests.research.helpers import config


@pytest.mark.engine
@pytest.mark.parametrize("architecture", ["independent", "swarm", "hierarchy"])
@pytest.mark.parametrize("recipe", ["linear_control", "investigate", "combine", "recover"])
def test_native_branch_matches_uninterrupted_run(tmp_path, monkeypatch, architecture, recipe):
    async def no_http(*args, **kwargs):
        raise AssertionError("No API requests allowed")
    monkeypatch.setattr(httpx.AsyncClient, "post", no_http)
    async def check():
        settings = {"change": {"mode": "patch_rfi", "response_budget": 1,
                               "response_delay": 2}} if recipe == "recover" else {}
        data = config(workers=2, architecture=architecture, recipe=recipe, **settings)
        manager = RunManager(Store(tmp_path))
        try:
            meta = await manager.create(EpisodeConfig.model_validate(data))
            original = manager.get(meta["id"])
            for _ in range(5):
                await original.advance()
            branch_meta = await checkpoint_copy_for_test(manager,original.id, 1)
            branch = manager.get(branch_meta["id"])
            assert branch.meta["status"] == "paused"
            assert branch.meta["parent_tick"] == 1
            for tick in range(2, 6):
                await branch.advance()
                for field in ["truth", "observations", "views", "actions",
                              "private_views", "messages", "coordinator", "decisions"]:
                    assert branch.frames[-1].get(field) == original.frames[tick].get(field), field
            assert original.meta["tick"] == 5
            if recipe == "investigate" and architecture == "independent":
                earlier = await checkpoint_copy_for_test(manager,branch.id, 0)
                assert earlier["tick"] == 0
        finally:
            await manager.close()
    asyncio.run(check())


def test_historical_run_has_clear_error(tmp_path):
    async def check():
        store = Store(tmp_path)
        store.update({"id": "a" * 32, "status": "errored", "tick": 3})
        with pytest.raises(ValueError, match="no execution checkpoints"):
            await RunManager(store).resume("a" * 32)
    asyncio.run(check())


@pytest.mark.engine
def test_restart_corruption_and_accounting(tmp_path, monkeypatch):
    async def no_http(*args, **kwargs):
        raise AssertionError("No API requests allowed")
    monkeypatch.setattr(httpx.AsyncClient, "post", no_http)
    async def check():
        store = Store(tmp_path)
        manager = RunManager(store)
        cfg = EpisodeConfig.model_validate(config(workers=1))
        meta = await manager.create(cfg)
        original = manager.get(meta["id"])
        await original.advance()
        await original.advance()
        expected = original.frames[2]
        await manager.close()
        store.recover()
        restarted = RunManager(store)
        try:
            branch = await checkpoint_copy_for_test(restarted,original.id, 1)
            restored = restarted.get(branch["id"])
            await restored.advance()
            assert restored.frames[-1]["truth"] == expected["truth"]
            assert restored.frames[-1]["private_views"] == expected["private_views"]
            snapshot = store.path(original.id) / "checkpoints/000001/service.bin"
            snapshot.write_bytes(snapshot.read_bytes() + b"corruption")
            with pytest.raises(ValueError, match="corrupted"):
                await checkpoint_copy_for_test(restarted,original.id, 1)
        finally:
            await restarted.close()
    asyncio.run(check())


@pytest.mark.engine
def test_mocked_openai_error_resumes_without_replaying_old_decisions(tmp_path, monkeypatch):
    calls = []
    failing = [False]
    async def mocked_post(client, url, **kwargs):
        assert url.startswith("https://api.openai.com/")
        calls.append(kwargs["json"])
        if failing[0]:
            raise httpx.ConnectError("fixture failure")
        answer = json.dumps({"action": "Sleep"})
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "status": "completed", "output": [{"type": "message", "content": [
                {"type": "output_text", "text": answer}]}],
            "usage": {"input_tokens": 10, "output_tokens": 4}})
    monkeypatch.setattr(httpx.AsyncClient, "post", mocked_post)
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-not-real")
    async def check():
        data = config(workers=1)
        data["cognition"] = {"provider": "openai", "model": "fixture",
                             "max_team_tokens": 1000000}
        manager = RunManager(Store(tmp_path))
        try:
            meta = await manager.create(EpisodeConfig.model_validate(data))
            original = manager.get(meta["id"])
            for _ in range(3):
                await original.advance()
            assert len(calls) == 3
            failing[0] = True
            with pytest.raises(httpx.ConnectError):
                await original.advance()
            paid = original.cognition.used
            assert original.meta["tick"] == 3
            count = len(calls)
            failing[0] = False
            branch_meta = await manager.resume(original.id)
            branch = manager.get(branch_meta["id"])
            assert len(calls) == count
            assert branch.cognition.used == paid
            assert branch.meta["tick"] == 3
            await branch.advance()
            assert len(calls) == count + 1
            assert branch.meta["tick"] == 4
            assert branch.cognition.used == paid + 14
        finally:
            await manager.close()
    asyncio.run(check())


@pytest.mark.engine
def test_resume_api_continues_same_run(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.app.api import create_app
    async def no_http(*args, **kwargs):
        raise AssertionError("No API requests allowed")
    monkeypatch.setattr(httpx.AsyncClient, "post", no_http)
    with TestClient(create_app(tmp_path)) as client:
        original = client.post("/api/runs", json=config(workers=1))
        assert original.status_code == 201, original.text
        run_id = original.json()["id"]
        stepped = client.post(f"/api/runs/{run_id}/step", json={})
        assert stepped.status_code == 200, stepped.text
        client.post(f"/api/runs/{run_id}/control/stop")
        branch = client.post(f"/api/runs/{run_id}/resume?tick=1")
        assert branch.status_code == 201, branch.text
        assert branch.json()["status"] == "paused"
        assert branch.json()["id"] == run_id
        assert branch.json()["resumed_from_tick"] == 1
        assert branch.json()["tick"] == 1
        assert len(client.get("/api/runs").json()) == 1
        assert client.post(f"/api/runs/{run_id}/resume?tick=999").status_code == 409


@pytest.mark.engine
def test_default_reasoning_checkpoint_migration(tmp_path, monkeypatch):
    import hashlib
    import pickle
    from backend.app.checkpoints import signature
    from backend.app.storage import digest
    async def no_http(*args, **kwargs):
        raise AssertionError("No API requests allowed")
    monkeypatch.setattr(httpx.AsyncClient, "post", no_http)
    async def check():
        store = Store(tmp_path)
        manager = RunManager(store)
        try:
            meta = await manager.create(EpisodeConfig.model_validate(config(workers=1)))
            original = manager.get(meta["id"])
            checkpoint = original.directory / "checkpoints/000000"
            payload = pickle.loads((checkpoint / "service.bin").read_bytes())
            payload["state"]["config"].cognition.__dict__.pop("reasoning_effort")
            raw_config = json.loads((original.directory / "config.json").read_text())
            raw_config["cognition"].pop("reasoning_effort")
            old_hash = digest(raw_config)
            payload["state"]["meta"]["config_hash"] = old_hash
            (checkpoint / "service.bin").write_bytes(pickle.dumps(payload))
            manifest = json.loads((checkpoint / "manifest.json").read_text())
            manifest.pop("signature")
            manifest["config_hash"] = old_hash
            manifest["execution_fingerprint"] = "333ddb59b9a5788caa69b18c0d8afd6e22e90db1a9c924c6b910df5089635149"
            manifest["files"]["service.bin"] = hashlib.sha256((checkpoint / "service.bin").read_bytes()).hexdigest()
            manifest["signature"] = signature(store, manifest)
            store.write_json(checkpoint / "manifest.json", manifest)
            store.write_json(original.directory / "config.json", raw_config)
            original.meta["config_hash"] = old_hash
            store.update(original.meta)
            branch = await checkpoint_copy_for_test(manager,original.id, 0)
            restored = manager.get(branch["id"])
            assert restored.config.cognition.reasoning_effort == "none"
            await restored.advance()
            await original.advance()
            assert restored.frames[-1]["truth"] == original.frames[-1]["truth"]
        finally:
            await manager.close()
    asyncio.run(check())


@pytest.mark.engine
def test_resume_reads_utf8_config_on_windows_default_encoding(tmp_path, monkeypatch):
    from pathlib import Path
    from backend.app.settings import DATA_ROOT
    async def no_http(*args, **kwargs):
        raise AssertionError("No API requests allowed")
    monkeypatch.setattr(httpx.AsyncClient, "post", no_http)
    native_read = Path.read_text
    def windows_read(path, encoding=None, errors=None, **kwargs):
        if encoding is None:
            encoding = "cp1252"
        return native_read(path, encoding=encoding, errors=errors, **kwargs)
    async def check():
        manager = RunManager(Store(tmp_path))
        try:
            data = config(workers=2, architecture="hierarchy")
            data["name"] = "Research \u00b7 hierarchy \u2014 \u062a\u062c\u0631\u0628\u0629"
            meta = await manager.create(EpisodeConfig.model_validate(data))
            original = manager.get(meta["id"])
            await original.advance()
            await original.stop()
            monkeypatch.setattr(Path, "read_text", windows_read)
            branch_meta = await manager.resume(original.id, 1)
            branch = manager.get(branch_meta["id"])
            assert branch.config == original.config
            assert branch.config.name == data["name"]
            assert branch.meta["status"] == "paused"
        finally:
            await manager.close()
    asyncio.run(check())
