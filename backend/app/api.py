"""Local researcher API. Creating a run initializes it; only explicit controls step."""

import asyncio
import gzip
import re

import io

import json

import os

import httpx

import zipfile

from contextlib import asynccontextmanager

from pathlib import Path

from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request

from fastapi.responses import FileResponse, JSONResponse, Response

from fastapi.staticfiles import StaticFiles

from pydantic import BaseModel, ConfigDict, Field

from backend.app.evaluation import compare_runs, expand

from backend.app.runs import RunManager

from backend.app.settings import DATA_ROOT, ROOT, engine_python

from backend.app.storage import Store

from packages.contracts.models import EpisodeConfig, ExperimentSpec, StepRequest, ENGINE_COMMIT

from packages.contracts.capabilities import profiles

from backend.app.baselines import describe_policy

from backend.app.batches import Batch

from backend.app.studies import Study, FreezeRequest

from backend.app.experiment_plans import ExperimentPlan, expand_plan

from backend.app.benchmarks import summarize_batch





class CompareRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    run_ids: list[str] = Field(min_length=2, max_length=10000)





class BatchExecution(BaseModel):

    model_config = ConfigDict(extra='forbid')

    confirm_execution: bool = False

    max_jobs: int = Field(default=1, ge=1, le=10000)

    technical_retries: int = Field(default=0, ge=0, le=2)

    parallelism: int = Field(default=1, ge=1, le=16)

    allow_live: bool = False

    test_id: str | None = Field(default=None,min_length=1,max_length=80)





def create_app(data_root: Path = DATA_ROOT):

    store = Store(data_root)

    manager = RunManager(store)

    batch_tasks = {}
    batch_runners = {}



    def sync_test_attempt(meta):
        batch_id = meta.get('batch_id')
        if not batch_id:
            return
        batch = batch_runners.get(batch_id) or Batch(store, batch_id)
        if not batch.path.exists():
            return
        state = batch.active_state if getattr(batch, 'active_state', None) is not None else batch.read()
        changed = False
        for job in state['jobs']:
            for attempt in job['attempts']:
                if attempt['run_id'] != meta['id']:
                    continue
                # Only the latest attempt can be continued; never revive a superseded one.
                if job['status']=='excluded' or attempt is not job['attempts'][-1]:
                    continue
                attempt.update(status=meta['status'], metrics=meta.get('metrics', {}), reason=meta.get('termination_reason'))
                if meta['status'] in ('completed','errored','stopped','interrupted'):
                    attempt['ended_at'] = meta.get('updated_at')
                else:
                    attempt.pop('ended_at', None)
                if meta.get('error'):
                    attempt['error'] = meta['error']
                else:
                    attempt.pop('error', None)
                job['status'] = 'running' if meta['status']=='running' else 'completed' if meta['status'] in ('completed','errored') else 'pending'
                changed = True
        if changed:
            if not (batch_id in batch_tasks and not batch_tasks[batch_id].done()):
                state['active_test_ids'] = sorted({j['test_id'] for j in state['jobs'] if j['status']=='running' and j.get('test_id')})
                state['status'] = 'running' if any(j['status']=='running' for j in state['jobs']) else 'completed' if all(j['status'] in ('completed','excluded') for j in state['jobs']) else 'paused'
            state['updated_at'] = meta.get('updated_at')
            store.write_json(batch.path, state)
    store.on_run_update = sync_test_attempt

    @asynccontextmanager

    async def lifespan(app):

        store.migrate_experiment_runs()

        store.recover()

        for path in (store.root/'batches').glob('*/queue.json'):

            Batch(store, path.parent.name).recover()

        yield

        for batch_id, task in batch_tasks.items():

            if not task.done():

                Batch(store, batch_id).request_stop()

        await asyncio.gather(*batch_tasks.values(), return_exceptions=True)

        await manager.close()



    app = FastAPI(title="AbstractCyberSim Workbench", version="0.1.0", lifespan=lifespan)

    alias_file = store.root / 'run-aliases.json'
    run_aliases = json.loads(alias_file.read_text(encoding='utf-8')) if alias_file.exists() else {}
    @app.middleware('http')
    async def canonical_run_path(request, call_next):
        parts = request.scope['path'].split('/')
        if len(parts) >= 4 and parts[1:3] == ['api', 'runs'] and parts[3] in run_aliases:
            parts[3] = run_aliases[parts[3]]
            path = '/'.join(parts)
            request.scope['path'] = path
            request.scope['raw_path'] = path.encode('utf-8')
        return await call_next(request)

    app.state.store, app.state.manager = store, manager



    @app.exception_handler(KeyError)

    async def missing(request, exc):

        from fastapi.responses import JSONResponse

        return JSONResponse(status_code=404, content={"detail": str(exc.args[0])})



    @app.exception_handler(ValueError)

    async def invalid(request, exc):

        from fastapi.responses import JSONResponse

        return JSONResponse(status_code=409, content={"detail": str(exc)})



    @app.exception_handler(RuntimeError)

    async def runtime(request, exc):

        from fastapi.responses import JSONResponse

        return JSONResponse(status_code=503, content={"detail": str(exc)})



    @app.middleware("http")

    async def local_origin(request: Request, call_next):

        # A local app has no external account/authentication flow. Restrict

        # mutating browser requests to this origin; no permissive CORS wildcard.

        if request.method not in ["GET", "HEAD", "OPTIONS"]:

            origin = request.headers.get("origin")

            allowed = {f"http://{host}:{port}" for host in ["127.0.0.1", "localhost"] for port in [request.url.port or 80, 5173]}

            if origin and origin not in allowed:

                from fastapi.responses import JSONResponse

                return JSONResponse(status_code=403, content={"detail": "Local workbench origin required"})

        return await call_next(request)



    @app.get("/api/capabilities")

    async def capabilities():

        try:

            interpreter, setup_error = engine_python(), None

        except RuntimeError as exc:

            interpreter, setup_error = None, str(exc)

        available = profiles()

        for profile in available:

            try:

                engine_python(profile["id"])

                profile.update(engine_interpreter_available=True, setup_error=None)

            except RuntimeError as exc:

                profile.update(engine_interpreter_available=False, setup_error=str(exc))

        return {"version": "0.2.0", "schema_version": "1.0", "engine_commit": ENGINE_COMMIT, "engine_interpreter_available": bool(interpreter), "setup_error": setup_error, "profiles": available, "architectures": ["hierarchy", "swarm", "independent"], "providers": ["scripted", "ollama", "openai"], "scripted_policies": [describe_policy(n) for n in ["legacy", "local_rules", "local_replan", "local_search", "fixed_workflow", "evidence_controller", "observed_planner"]], "default_config": EpisodeConfig().model_dump(), "episode_schema": EpisodeConfig.model_json_schema(), "experiment_schema": ExperimentSpec.model_json_schema(), "auto_runs": False, "unsupported": ["arbitrary zone topology", "real authentication or security testing", "benign-user/phishing qualification", "Impact mission", "non-OpenAI hosted LLM adapters"]}



    @app.get("/api/runs")

    async def list_runs(scope: Literal['standalone','experiment','all'] = 'standalone'):

        return store.list(scope=scope)



    @app.get("/api/models")

    async def model_choices(provider: Literal["ollama", "openai"]):

        if provider == "openai":

            return {"models": [

                {"id": "gpt-6-luna", "label": "GPT-6 Luna"},
                {"id": "gpt-5.4-mini", "label": "GPT-5.4 mini"},

                {"id": "gpt-5.4-nano", "label": "GPT-5.4 nano · deprecated"},

                {"id": "gpt-4.1-mini", "label": "GPT-4.1 mini · deprecated"},

                {"id": "gpt-4.1", "label": "GPT-4.1"},

                {"id": "gpt-4o-mini", "label": "GPT-4o mini"},

            ], "source": "curated"}

        try:

            async with httpx.AsyncClient(timeout=5) as client:

                response = await client.get(

                    os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/") + "/api/tags")

                response.raise_for_status()

                names = sorted({item["name"] for item in response.json()["models"]})

        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:

            raise HTTPException(503, "Could not list installed models. Check that Ollama is running.") from exc

        return {"models": [{"id": name, "label": name} for name in names], "source": "installed"}



    @app.post("/api/configs/validate")

    async def validate_config(config: EpisodeConfig):

        return config.model_dump()



    @app.post("/api/runs", status_code=201)

    async def create_run(config: EpisodeConfig):

        return await manager.create(config)



    @app.get("/api/runs/{run_id}")

    async def get_run(run_id: str):

        return store.get(run_id)



    @app.delete("/api/runs/{run_id}")

    async def delete_run(run_id: str):

        await manager.delete(run_id)

        return {"id": run_id}



    @app.post("/api/runs/{run_id}/resume", status_code=201)

    async def resume_run(run_id: str, tick: int | None = Query(default=None, ge=0), token_budget: int | None = Query(default=None, ge=1000, le=10000000)):

        return await manager.resume(run_id, tick, token_budget=token_budget)



    @app.get("/api/runs/{run_id}/config")

    async def config(run_id: str):

        store.get(run_id)

        return json.loads((store.path(run_id) / "config.json").read_text(encoding="utf-8"))



    @app.get("/api/runs/{run_id}/frame")

    def frame(request: Request, run_id: str, tick: int | None = Query(default=None, ge=0)):
        # Keep disk I/O and serialization in FastAPI's worker pool. Store.frame
        # validates the saved JSON, so no recursive jsonable_encoder pass is needed.
        response = JSONResponse(store.frame(run_id, tick), headers={"Vary": "Accept-Encoding"})
        if len(response.body) < 1024:
            return response

        # Compress only saved frames and only with explicit client support.
        for value in request.headers.getlist("accept-encoding"):
            for coding in value.split(","):
                match = re.fullmatch(r"gzip(?:\s*;\s*q=(0(?:\.\d{0,3})?|1(?:\.0{0,3})?))?", coding.strip(), re.I)
                if match:
                    if float(match.group(1) or 1) == 0:
                        return response
                    return Response(gzip.compress(response.body, compresslevel=1), media_type="application/json",
                                    headers={"Content-Encoding": "gzip", "Vary": "Accept-Encoding"})
        return response



    @app.get("/api/runs/{run_id}/events")

    async def events(run_id: str, after: int = Query(default=0, ge=0)):

        return store.events(run_id, after)



    @app.post("/api/runs/{run_id}/step")

    async def step(run_id: str, request: StepRequest):

        run = manager.get(run_id)

        if run.meta["status"] == "running":

            raise ValueError("Pause before stepping or entering manual actions")

        return await run.advance({a: p.model_dump() for a, p in request.overrides.items()})



    @app.post("/api/runs/{run_id}/control/{command}")

    async def control(run_id: str, command: str):

        run = manager.get(run_id)

        if command == "start":

            return run.start()

        if command == "pause":

            return await run.pause()

        if command == "stop":

            return await run.stop()

        raise HTTPException(404, "Unknown control command")



    @app.get("/api/runs/{run_id}/qualification")

    async def qualification(run_id: str):

        store.get(run_id)

        path = store.path(run_id) / "qualification.json"

        if not path.is_file():

            raise HTTPException(404, "This historical profile has no research feasibility artifact")

        return json.loads(path.read_text(encoding="utf-8"))



    @app.get("/api/runs/{run_id}/export")

    async def export_run(run_id: str):

        store.get(run_id)

        run = manager.live.get(run_id)

        if run and run.meta["status"] == "running":

            raise ValueError("Pause the run before exporting a consistent evidence bundle")

        content = io.BytesIO()

        directory = store.path(run_id)

        with zipfile.ZipFile(content, "w", zipfile.ZIP_DEFLATED) as archive:

            for file in sorted(directory.rglob("*")):

                if file.is_file() and file.suffix != ".tmp":

                    archive.write(file, arcname=str(file.relative_to(directory)))

        return Response(content.getvalue(), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="run-{run_id}.zip"'})



    @app.get("/api/export/metrics.csv")

    async def csv():

        return Response(store.csv(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="research-metrics.csv"'})



    @app.post("/api/experiments/preview")

    async def preview(spec: ExperimentSpec):

        return expand(spec)



    @app.post('/api/experiments/prepare-pilot')

    async def prepare_pilot(spec: ExperimentSpec):

        from backend.app.preparation import prepare_pilot as prepare

        return prepare(spec)



    @app.post('/api/batches', status_code=201)

    async def save_batch(spec: ExperimentSpec, freeze_id: str | None = None, split: str | None = None):

        return Batch.create(store, expand(spec), freeze_id=freeze_id, split=split).read()



    @app.post('/api/experiment-plans/preview')

    async def preview_plan(plan: ExperimentPlan):

        return expand_plan(plan)



    @app.post('/api/experiment-plans', status_code=201)

    async def save_plan(plan: ExperimentPlan):

        return Batch.create(store, expand_plan(plan)).read()



    @app.get('/api/batches')

    async def list_batches():

        return [{'id': state['id'], 'name': state['name'], 'status': state['status'],

                 'created_at': state['created_at'], 'planner_spec': state.get('planner_spec')}

                for path in sorted((store.root/'batches').glob('*/queue.json'), reverse=True)

                if (state := json.loads(path.read_text(encoding='utf-8'))).get('planner_spec') and state.get('status')!='deleted']



    @app.get('/api/batches/{batch_id}/results')

    async def batch_results(batch_id: str, test_id: str | None = None):

        batch=Batch(store,batch_id)
        state=batch.read()
        if test_id is not None:
            state['jobs']=batch.selected_jobs(state,test_id)
        return summarize_batch(state)



    @app.get('/api/batches/{batch_id}/runs')

    async def experiment_runs(batch_id: str, test_id: str | None = None):

        Batch(store, batch_id).read()

        return store.list(scope='experiment', batch_id=batch_id, test_id=test_id)



    @app.get('/api/batches/{batch_id}')

    async def read_batch(batch_id: str):

        return Batch(store, batch_id).read()



    @app.post('/api/studies', status_code=201)

    async def freeze_study(request: FreezeRequest):

        return Study.create(store,request).read()



    @app.get('/api/studies')

    async def list_studies():

        entries = []

        for path in sorted((store.root/'studies').glob('*/freeze.json')):

            document = Study(store,path.parent.name).read()

            entries.append({'id':document['id'],'name':document['payload']['name'],

                            'purpose':document['payload']['purpose'],'worlds':len(document['payload']['worlds'])})

        return entries



    @app.get('/api/studies/{study_id}')

    async def read_study(study_id: str):

        return Study(store,study_id).read()



    @app.get('/api/studies/{study_id}/export')

    async def export_frozen_study(study_id: str):

        from backend.app.exports import export_study

        output=store.root/'studies'/study_id/'exports'/'study.zip'

        result=export_study(store,study_id,output)

        return FileResponse(result['path'],media_type='application/zip',filename='study-'+study_id+'.zip')



    @app.post('/api/batches/{batch_id}/stop')

    async def stop_batch(batch_id: str, test_id: str | None = None):

        batch = Batch(store, batch_id)

        state=batch.read()
        batch.selected_jobs(state,test_id)

        batch.request_stop(test_id)
        for run in list(manager.live.values()):
            if run.meta.get('batch_id')==batch_id and (test_id is None or run.meta.get('test_id')==test_id):
                run.stop_requested = True
                if run.meta['status'] != 'running':
                    await run.stop()

        return {'id':batch_id,'test_id':test_id,'stop_requested':True}

    @app.delete('/api/batches/{batch_id}/tests/{test_id:path}')
    async def delete_test(batch_id: str, test_id: str):
        batch=batch_runners.get(batch_id) or Batch(store,batch_id)
        batch.selected_jobs(batch.read(),test_id)
        batch.request_stop(test_id)
        result = batch.delete_test(test_id)
        for run_id, run in list(manager.live.items()):
            if run.meta.get('batch_id')==batch_id and run.meta.get('test_id')==test_id:
                await run.engine.close()
                manager.live.pop(run_id, None)
        return result



    @app.post('/api/batches/{batch_id}/execute')

    async def execute_batch(batch_id: str, request: BatchExecution):

        if not request.confirm_execution:

            raise ValueError('Explicit execution confirmation is required; saving and previewing are idle')

        batch = Batch(store, batch_id)

        state = batch.read()
        if state.get('planner_spec') and request.test_id is None:
            raise ValueError('Choose one test to run. Refresh the page to use the per-test controls.')
        selected=batch.selected_jobs(state,request.test_id)
        if any(j['status']=='pending' and j['attempts'] for j in selected):
            raise ValueError('Continue the original unfinished runs using Resume; fresh copies are disabled')
        if request.technical_retries:
            raise ValueError('Automatic fresh-run retries are disabled; resume the original interrupted run')

        if not request.allow_live and any(j['config']['cognition']['provider']!='scripted' for j in selected):

            raise ValueError('Live model execution must be explicitly enabled in the run request')

        if batch_id in batch_tasks and not batch_tasks[batch_id].done():

            raise ValueError('This queue is already running')

        async def execute():

            try:

                await batch.execute(max_jobs=request.max_jobs, technical_retries=request.technical_retries,

                                    parallelism=request.parallelism, allow_live=request.allow_live,test_id=request.test_id)

            except Exception as exc:

                failed = batch.read()

                failed.update(status='paused', error=str(exc))

                store.write_json(batch.path, failed)

            finally:
                batch.active_state=None



        task = asyncio.create_task(execute())

        # Consume exceptions for persistent-state inspection rather than losing

        # them as unhandled background-task warnings.

        task.add_done_callback(lambda finished: finished.exception() if not finished.cancelled() else None)

        batch_tasks[batch_id] = task
        batch_runners[batch_id] = batch

        return {'id':batch_id,'status':'running','max_jobs':request.max_jobs,'test_id':request.test_id}



    @app.post("/api/analysis/compare")

    async def compare(request: CompareRequest):

        return compare_runs(store.list(), request.run_ids)



    @app.get("/api/health")

    async def health():

        return {"status": "ok", "experiments_started_automatically": False}



    distribution = ROOT / "frontend/dist"

    if distribution.is_dir():

        app.mount("/assets", StaticFiles(directory=distribution / "assets"), name="assets")



        @app.get("/")

        async def index():

            return FileResponse(distribution / "index.html")

    return app





app = create_app()

