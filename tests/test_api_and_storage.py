import asyncio
import json
import httpx
import pytest
from backend.app.api import create_app
from backend.app.storage import Store


def test_api_startup_is_idle_and_planner_does_not_create_runs(tmp_path):
    async def check():
        app = create_app(tmp_path)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.get("/api/runs")).json() == []
            health = (await client.get("/api/health")).json()
            assert health["experiments_started_automatically"] is False
            preview = await client.post("/api/experiments/preview", json={})
            assert preview.status_code == 200
            assert preview.json()["job_count"] == 8
            assert (await client.get("/api/runs")).json() == []
            assert not app.state.manager.live
            blocked = await client.post("/api/runs", headers={"Origin": "https://unrelated.example"}, json={})
            assert blocked.status_code == 403
            bad = await client.post("/api/runs", json={"team": {"workers": 999}})
            assert bad.status_code == 422
    asyncio.run(check())


def test_storage_path_validation_and_restart_marks_native_state_interrupted(tmp_path):
    store = Store(tmp_path)
    with pytest.raises(KeyError):
        store.path("../config")
    run_id = "a" * 32
    store.update({"id": run_id, "status": "paused", "tick": 0})
    store.write_json(store.path(run_id) / "config.json", {"schema_version": "1.0"})
    store.recover()
    assert store.get(run_id)["status"] == "interrupted"
    assert json.loads((store.path(run_id) / "config.json").read_text())["schema_version"] == "1.0"


def test_delete_environment_moves_its_evidence_to_trash(tmp_path):
    async def check():
        app = create_app(tmp_path)
        store = app.state.store
        run_id = "a" * 32
        other_id = "b" * 32
        for candidate in (run_id, other_id):
            store.update({"id": candidate, "status": "completed", "tick": 0})
            store.write_json(store.path(candidate) / "config.json", {"name": "Named environment"})
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            url = f"/api/runs/{run_id}"
            assert (await client.delete(url, headers={"Origin": "https://unrelated.example"})).status_code == 403
            assert (await client.delete(url)).status_code == 200
            assert (await client.get(url)).status_code == 404
            assert (await client.get(url + "/config")).status_code == 404
            assert (await client.delete(url)).status_code == 404
            assert [m["id"] for m in (await client.get("/api/runs")).json()] == [other_id]
        assert not store.path(run_id).exists()
        assert (store.run_trash_path(run_id) / "config.json").is_file()
        assert store.path(other_id).is_dir()
        store.recover()
        assert not store.path(run_id).exists()
    asyncio.run(check())


def test_delete_preserves_running_and_study_linked_environments(tmp_path):
    async def check():
        app = create_app(tmp_path)
        store = app.state.store
        running, batch, source = ("a" * 32, "b" * 32, "c" * 32)
        store.update({"id": running, "status": "running", "tick": 0})
        store.update({"id": batch, "status": "completed", "tick": 0, "batch_id": "d" * 32})
        store.update({"id": source, "status": "completed", "tick": 0})
        store.write_json(tmp_path / "studies" / "example" / "freeze.json", {"worlds": [{"source_run_id": source}]})
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            for candidate in (running, batch, source):
                assert (await client.delete(f"/api/runs/{candidate}")).status_code == 409
                assert store.path(candidate).is_dir()
    asyncio.run(check())


def test_model_choices_do_not_generate_or_expose_keys(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    async def installed(client, url, **kwargs):
        assert url.endswith("/api/tags")
        return httpx.Response(200, request=httpx.Request("GET", url),
            json={"models": [{"name": "qwen3.5:9b"}, {"name": "qwen3.5:4b"},
                             {"name": "qwen3.5:4b"}]})
    monkeypatch.setattr(httpx.AsyncClient, "get", installed)
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-secret")
    with TestClient(create_app(tmp_path)) as client:
        local = client.get("/api/models?provider=ollama")
        assert [m["id"] for m in local.json()["models"]] == ["qwen3.5:4b", "qwen3.5:9b"]
        hosted = client.get("/api/models?provider=openai")
        assert "gpt-5.4-nano" in [m["id"] for m in hosted.json()["models"]]
        assert "fixture-secret" not in hosted.text
        assert client.get("/api/models?provider=invalid").status_code == 422
