"""Offline fair-evaluation controls: fake HTTP, fake runs, no native episodes."""
import asyncio
import copy
import hashlib
import json
import uuid
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from backend.app import evaluation_controls as ec
from backend.app.batches import Batch
from backend.app.bridge import EngineBridge
from backend.app.providers import BudgetExceeded, InvalidDecision
from backend.app.storage import Store
from backend.app.studies import Study, model_artifact
from backend.app.token_counting import result as counted_result
from packages.contracts.models import EpisodeConfig
from tests.research.test_citation_diagnostics import saved as saved_swarm

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def forbid_live(monkeypatch):
    async def forbidden(*args, **kwargs):
        raise AssertionError('No model, tokenizer helper or native engine is authorized')
    monkeypatch.setattr(EngineBridge, 'start', forbidden)
    monkeypatch.setattr(httpx.AsyncClient, 'post', forbidden)
    monkeypatch.setattr('backend.app.providers.count_requests', forbidden)


def draft():
    return json.loads((ROOT/'configs/cognition-evaluation-draft-v1.json').read_text(encoding='utf-8'))


def policy(**updates):
    values = draft()['controls']
    values.update(execution_seconds=2, cleanup_seconds=.1, evidence_seconds=.1,
                  review_reference='OFFLINE MOCK REVIEW ONLY')
    values.update(updates)
    return ec.EvaluationControls.model_validate(values)


def plan(*, live=False):
    result = ec.draft_matrix(draft(), ROOT)
    kind = 'qwen_organizational_guidance_v1' if live else 'evidence_controller'
    result['jobs'] = [j for j in result['jobs'] if j['cell_id']=='dev-investigate-2' and j['treatment_id']==kind]
    return result


def test_draft_is_bounded_deterministic_paired_and_unapproved():
    before = draft(); result = ec.draft_matrix(before, ROOT)
    assert result == ec.draft_matrix(draft(), ROOT) and before == draft()
    assert result['job_count']==84 and len({j['job_id'] for j in result['jobs']})==84
    assert result['max_live_tokens']==28*40000
    assert result['evaluation_controls']['review_reference'] is None
    assert {j['split'] for j in result['jobs']} == {'development','validation','test'}
    assert {j['config']['scenario']['research']['recipe'] for j in result['jobs']} == {'linear_control','investigate','combine','recover'}
    assert {j['config']['team']['workers'] for j in result['jobs']} == {2,4}
    for job in result['jobs']:
        assert sum(j['pair_key']==job['pair_key'] for j in result['jobs'])==2
        cfg=job['config']
        assert cfg['schedule']['max_ticks']==180 and cfg['resources']['team_access_attempts']==12
        assert cfg['cognition']['timeout_seconds']==300 and cfg['cognition']['max_output_tokens']==512
        assert cfg['communication']['bytes_per_tick']==1000000
    assert result['sample_size_status']=='coverage_scaffold_not_a_final_study_sample'


@pytest.mark.parametrize('field', ['timeout','tokens','model','temperature','context','output','workers',
                                  'capacity','attempts','transport','start','seed','roles','horizon'])
def test_unequal_resource_or_world_pairs_are_rejected(field):
    jobs=plan(live=True)['jobs']; cfg=jobs[1]['config']
    if field in ('timeout','tokens','model','temperature','context','output'):
        name={'timeout':'timeout_seconds','tokens':'max_team_tokens','model':'model',
              'temperature':'temperature','context':'ollama_num_ctx','output':'max_output_tokens'}[field]
        cfg['cognition'][name] = 'another-model' if field=='model' else 1 if field=='temperature' else cfg['cognition'][name]+1
    elif field=='workers': cfg['team']['workers']=4
    elif field=='capacity': cfg['schedule']['mode']='team_cap_one'
    elif field=='attempts': cfg['resources']['team_access_attempts']=11
    elif field=='transport': cfg['communication']['extra_delay']=2
    elif field=='start': cfg['scenario']['research']['initial_access']='matched_split_entry'
    elif field=='seed': cfg['communication']['seed']+=1
    elif field=='roles': cfg['scenario']['research']['seed_namespaces']['recipe']+=1
    elif field=='horizon': cfg['schedule']['max_ticks']+=1
    with pytest.raises(ValueError): policy().verify_jobs(jobs)


def test_duplicate_pair_and_cross_split_materialization_are_rejected():
    p=policy(); jobs=plan()['jobs']
    with pytest.raises(ValueError, match='exactly matched'): p.verify_jobs(jobs[:1])
    with pytest.raises(ValueError, match='exactly matched'): p.verify_jobs(jobs+jobs)
    data=draft(); same=copy.deepcopy(data['cells'][0]); same.update(id='duplicate-world',split='test')
    data['cells'].append(same)
    with pytest.raises(ValueError, match='crosses splits'): ec.draft_matrix(data,ROOT)


def test_draft_cell_limit_applies_before_expansion():
    data=draft(); data['cells']*=3
    with pytest.raises(ValueError,match='before expansion'): ec.draft_matrix(data,ROOT)


def test_cli_evaluation_preview_is_read_only(monkeypatch,capsys):
    from backend.app import cli
    monkeypatch.setattr(cli,'arguments',lambda:SimpleNamespace(command='evaluation-preview',config=ROOT/'configs/cognition-evaluation-draft-v1.json'))
    def forbidden(*args): raise AssertionError('Preview must not create a store or queue')
    monkeypatch.setattr(cli,'Store',forbidden)
    cli.main()
    result=json.loads(capsys.readouterr().out)
    assert result['job_count']==84 and result['evaluation_controls']['review_reference'] is None


def mocked_transport(monkeypatch, replies, *, unknown=False, delayed=False):
    requests=[]; timeouts=[]
    async def counter(requests): return [counted_result(r, 10) for r in requests]
    class Client:
        def __init__(self, **kwargs): timeouts.append(kwargs['timeout'])
        async def __aenter__(self): return self
        async def __aexit__(self,*args): pass
        async def post(self, url, json):
            requests.append(json)
            if delayed: await asyncio.sleep(100)
            data={'model':'qwen3.5:4b','message':{'content':replies.pop(0)}}
            if not unknown: data.update(prompt_eval_count=10,eval_count=4)
            return SimpleNamespace(status_code=200,raise_for_status=lambda:None,json=lambda:data)
    monkeypatch.setattr('backend.app.providers.count_requests',counter)
    monkeypatch.setattr(httpx,'AsyncClient',Client)
    return requests,timeouts


def test_coordinator_workers_and_repair_share_accounting_and_http_limits(tmp_path,monkeypatch):
    requests,timeouts=mocked_transport(monkeypatch,['{"Red_0":null}','invalid','{"action":"Sleep"}','{"action":"Sleep"}'])
    p=policy(); c=ec.EvaluationCognition(p.cognition,tmp_path/'t.jsonl',p,float('inf'))
    async def check():
        assert await c.coordinator({'workers':['Red_0']},{})=={}
        assert (await c.worker('Red_0',{}, {'action':'Sleep'}))['action']=='Sleep'
        assert (await c.worker('Red_1',{}, {'action':'Sleep'}))['action']=='Sleep'
    asyncio.run(check())
    assert c.calls==4 and c.used==56 and c.unknown_usage==0
    assert c.actor_usage['Coordinator']['charged_tokens']==14
    assert c.actor_usage['Red_0']['repair_calls']==1 and c.actor_usage['Red_0']['charged_tokens']==28
    assert timeouts==[300]*4
    assert all(r['model']=='qwen3.5:4b' and r['think'] is False and r['truncate'] is False
               and r['shift'] is False and r['options']=={'temperature':0.0,'num_predict':512,'num_ctx':24576} for r in requests)


def test_request_cap_is_checked_before_format_repair_dispatch(tmp_path,monkeypatch):
    requests,_=mocked_transport(monkeypatch,['invalid'])
    p=policy(max_provider_requests=1); c=ec.EvaluationCognition(p.cognition,tmp_path/'t',p,float('inf'))
    with pytest.raises(ec.ProviderRequestLimit): asyncio.run(c.worker('Red_0',{}, {'action':'Sleep'}))
    assert c.calls==len(requests)==1 and c.limit_reached and c.used==14


def test_invalid_decisions_cannot_be_accepted_or_fall_back_to_suggestion(tmp_path,monkeypatch):
    requests,_=mocked_transport(monkeypatch,['{"action":"FORGED"}']*2)
    p=policy(); c=ec.EvaluationCognition(p.cognition,tmp_path/'t',p,float('inf'))
    with pytest.raises(InvalidDecision): asyncio.run(c.worker('Red_0',{}, {'action':'Sleep'}))
    assert c.calls==len(requests)==2


def test_coordinator_cannot_assign_another_organizations_actor(tmp_path,monkeypatch):
    requests,_=mocked_transport(monkeypatch,['{"Red_7":{"action":"Sleep"}}'])
    p=policy(); c=ec.EvaluationCognition(p.cognition,tmp_path/'t',p,float('inf'))
    with pytest.raises(InvalidDecision): asyncio.run(c.coordinator({'workers':['Red_0','Red_1']},{}))
    assert len(requests)==1


def test_unknown_usage_reservation_exhausts_shared_budget_without_free_retry(tmp_path,monkeypatch):
    requests,_=mocked_transport(monkeypatch,['{"action":"Sleep"}'],unknown=True)
    p=policy(); p.cognition.max_team_tokens=2000
    c=ec.EvaluationCognition(p.cognition,tmp_path/'t',p,float('inf'))
    async def check():
        await c.worker('Red_0',{}, {'action':'Sleep'})
        with pytest.raises(BudgetExceeded): await c.coordinator({'workers':['Red_0']},{})
    asyncio.run(check())
    assert c.calls==len(requests)==1 and c.unknown_usage==1 and c.used==1546


@pytest.mark.parametrize('stage',['preparation','http'])
def test_absolute_request_timeout_covers_preparation_and_http(tmp_path,monkeypatch,stage):
    requests,_=mocked_transport(monkeypatch,[],delayed=True)
    async def slow_counter(*args): await asyncio.sleep(100)
    if stage=='preparation': monkeypatch.setattr('backend.app.providers.count_requests',slow_counter)
    p=policy(); p.cognition.timeout_seconds=1
    c=ec.EvaluationCognition(p.cognition,tmp_path/'t',p,float('inf'))
    with pytest.raises(ec.RequestDeadlineExceeded): asyncio.run(c.worker('Red_0',{}, {'action':'Sleep'}))
    assert c.timeout_reason=='provider_request_deadline'
    assert c.calls==(0 if stage=='preparation' else 1)
    assert c.unknown_usage==(0 if stage=='preparation' else 1)


def test_episode_deadline_preempts_longer_provider_deadline(tmp_path,monkeypatch):
    requests,_=mocked_transport(monkeypatch,[],delayed=True)
    p=policy()
    async def check():
        c=ec.EvaluationCognition(p.cognition,tmp_path/'t',p,asyncio.get_running_loop().time()+.03)
        with pytest.raises(ec.RequestDeadlineExceeded): await c.worker('Red_0',{}, {'action':'Sleep'})
        assert c.timeout_reason=='episode_execution_deadline' and c.unknown_usage==1
    asyncio.run(check())
    assert len(requests)==1


class FakeRun:
    behavior='normal'
    created=[]
    def __init__(self,cfg,store):
        self.config,self.store=cfg,store
        self.id=uuid.uuid4().hex; self.directory=store.path(self.id)
        self.directory.mkdir(parents=True)
        self.meta={'id':self.id,'status':'ready','tick':0,'termination_reason':None,'condition_hash':'fixture'}
        self.frames=[]; self.engine=SimpleNamespace(process=None); self.closed=False
        self.created.append(self)
    async def initialize(self): pass
    async def advance(self):
        if self.behavior=='slow': await asyncio.sleep(100)
        if self.behavior=='error': raise RuntimeError('Mock engine fault')
        self.meta['tick']+=1
        if self.meta['tick']==2: self.meta.update(status='completed',termination_reason='tick_limit',metrics={'success':False})
    async def stop(self): self.closed=True


def test_existing_batch_runs_full_terminal_flow_with_separate_receipt(tmp_path):
    p=policy(); batch=Batch.create(Store(tmp_path),plan(),evaluation_controls=p.model_dump())
    result=asyncio.run(batch.execute(max_jobs=2,run_factory=FakeRun))
    assert result['status']=='completed' and all(len(j['attempts'])==1 for j in result['jobs'])
    for job in result['jobs']:
        attempt=job['attempts'][0]; receipt=attempt['evaluation_receipt']
        assert attempt['metrics']=={'success':False} and attempt['reason']=='tick_limit'
        assert receipt['outcome_class']=='recorded_policy_outcome' and receipt['cleanup']=='closed'
        assert not receipt['scientific_retry'] and receipt['version']==ec.VERSION
        assert (batch.store.path(attempt['run_id'])/'evaluation-controls.json').exists()
    assert Batch.create(batch.store,plan(),evaluation_controls=p.model_dump()).id==batch.id
    p.execution_seconds+=1
    assert Batch.create(batch.store,plan(),evaluation_controls=p.model_dump()).id!=batch.id


@pytest.mark.parametrize('reason',['draft','retries','no_freeze','tampered'])
def test_execution_gates_fail_before_constructing_any_run(tmp_path,reason):
    p=policy(); live=reason=='no_freeze'
    if reason=='draft': p.review_reference=None
    batch=Batch.create(Store(tmp_path),plan(live=live),evaluation_controls=p.model_dump())
    if reason=='tampered':
        state=batch.read(); state['evaluation_controls']['execution_seconds']+=1
        batch.store.write_json(batch.path,state)
    def forbidden(*args): raise AssertionError('Run must not be constructed')
    with pytest.raises(ValueError):
        asyncio.run(batch.execute(technical_retries=1 if reason=='retries' else 0,run_factory=forbidden))


@pytest.mark.parametrize('behavior,reason',[('slow','episode_execution_deadline'),('error','batch_execution_error')])
def test_technical_failures_are_distinct_and_never_retried(tmp_path,behavior,reason):
    p=policy(); p.execution_seconds=.03
    class Broken(FakeRun): pass
    Broken.behavior=behavior; Broken.created=[]
    batch=Batch.create(Store(tmp_path),plan(),evaluation_controls=p.model_dump())
    result=asyncio.run(batch.execute(max_jobs=1,run_factory=Broken))
    first=result['jobs'][0]; attempt=first['attempts'][0]
    assert first['status']=='completed' and len(first['attempts'])==1
    assert attempt['status']=='errored' and attempt['reason']==reason
    assert attempt['evaluation_receipt']['outcome_class']=='technical_or_interrupted'
    assert Broken.created[0].closed
    asyncio.run(batch.execute(max_jobs=1,run_factory=Broken))
    assert len(batch.read()['jobs'][0]['attempts'])==1


def test_supervisor_cancellation_is_saved_and_cleanup_runs(tmp_path):
    class Slow(FakeRun): behavior='slow'
    p=policy(); batch=Batch.create(Store(tmp_path),plan(),evaluation_controls=p.model_dump())
    async def check():
        task=asyncio.create_task(batch.execute(run_factory=Slow))
        await asyncio.sleep(.03); task.cancel()
        with pytest.raises(asyncio.CancelledError): await task
    asyncio.run(check())
    state=batch.read(); first=state['jobs'][0]
    assert state['status']=='paused' and first['status']=='completed'
    assert first['attempts'][0]['reason']=='supervisor_or_caller_cancelled'
    assert first['attempts'][0]['evaluation_receipt']['cleanup']=='closed'


def test_cleanup_timeout_kills_and_reaps_only_owned_engine(tmp_path):
    class Process:
        returncode=None; killed=False; reaped=False
        def kill(self): self.killed=True; self.returncode=-1
        async def wait(self): self.reaped=True
    class SlowClose(FakeRun):
        async def stop(self): await asyncio.sleep(100)
    p=policy(); run=SlowClose(EpisodeConfig.model_validate(plan()['jobs'][0]['config']),Store(tmp_path))
    process=Process(); run.engine.process=process
    async def check():
        session=ec.EvaluationSession(run,p,asyncio.get_running_loop().time())
        await session.close()
    asyncio.run(check())
    assert process.killed and process.reaped and run.engine.process is None
    assert run.meta['termination_reason']=='cleanup_failure'
    assert run.meta['evaluation_receipt']['cleanup']=='owned_engine_killed_and_reaped'


def test_external_cancel_during_cleanup_is_not_lost(tmp_path):
    class SlowClose(FakeRun):
        async def stop(self): await asyncio.sleep(100)
    p=policy()
    run=SlowClose(EpisodeConfig.model_validate(plan()['jobs'][0]['config']),Store(tmp_path))
    async def check():
        session=ec.EvaluationSession(run,p,asyncio.get_running_loop().time())
        task=asyncio.create_task(session.close()); await asyncio.sleep(.01); task.cancel()
        await task
    asyncio.run(check())
    assert run.meta['status']=='interrupted'
    assert run.meta['termination_reason']=='supervisor_or_caller_cancelled'


def test_slow_receipt_write_is_reported_as_evidence_overrun(tmp_path,monkeypatch):
    import time
    store=Store(tmp_path)
    run=FakeRun(EpisodeConfig.model_validate(plan()['jobs'][0]['config']),store)
    original=store.write_json
    def slow_write(path,value):
        time.sleep(.05)
        original(path,value)
    monkeypatch.setattr(store,'write_json',slow_write)
    async def check():
        session=ec.EvaluationSession(run,policy(execution_seconds=.01,cleanup_seconds=.01,evidence_seconds=.01),asyncio.get_running_loop().time())
        await session.close()
    asyncio.run(check())
    assert run.meta['termination_reason']=='evidence_deadline_overrun'
    assert run.meta['evaluation_receipt']['outcome_class']=='technical_or_interrupted'


@pytest.mark.parametrize('matching',[False,True])
@pytest.mark.parametrize('live',[False,True])
def test_live_and_baseline_controls_must_match_frozen_protocol_before_fake_episode(tmp_path,monkeypatch,matching,live):
    import backend.app.studies as studies
    p=policy(); calls=[]
    class Frozen:
        def __init__(self,store,identity): self.id=identity
        def check_sources(self): pass
        def bind(self,*args): return {'technical_world_hash':studies.digest({}),'causal_world_hash':'fixture-world'}
        def read(self): return {'payload':{'purpose':'proposed_study','protocol':{'evaluation_controls':p.model_dump() if matching else {}}}}
        async def check_model_server(self,models): calls.append(models)
    class FrozenRun(FakeRun):
        async def initialize(self): self.store.write_json(self.directory/'world.json',{})
        async def advance(self): self.meta.update(status='completed',termination_reason='tick_limit')
    monkeypatch.setattr(studies,'Study',Frozen)
    batch=Batch.create(Store(tmp_path),plan(live=live),freeze_id='a'*32,split='development',evaluation_controls=p.model_dump())
    if not matching:
        with pytest.raises(ValueError,match='bound into'): asyncio.run(batch.execute(run_factory=FrozenRun,allow_live=True))
        assert not calls and not batch.read()['jobs'][0]['attempts']
    else:
        result=asyncio.run(batch.execute(run_factory=FrozenRun,allow_live=True))
        assert calls==([{'qwen3.5:4b'}] if live else []) and len(result['jobs'][0]['attempts'])==1


def test_scientific_freeze_cannot_use_unbounded_legacy_queue(tmp_path,monkeypatch):
    import backend.app.studies as studies
    class Frozen:
        def __init__(self,*args): pass
        def check_sources(self): pass
        def read(self): return {'payload':{'purpose':'proposed_study'}}
        def bind(self,*args): pass
    monkeypatch.setattr(studies,'Study',Frozen)
    batch=Batch.create(Store(tmp_path),plan(),freeze_id='a'*32,split='development')
    with pytest.raises(ValueError,match='explicit shared'): asyncio.run(batch.execute(run_factory=FakeRun))


def test_native_saved_metrics_do_not_depend_on_model_rationale(saved_swarm):
    from backend.app.evaluation import metrics
    frames,_,_,_=saved_swarm
    usage=frames[-1]['cognition']
    original=metrics(frames,usage,8,'qualification_early_stop')
    changed=copy.deepcopy(frames)
    for frame in changed:
        for action in frame['actions']:
            action['proposal']['rationale']='Unsupported claim: this action won the entire mission'
    assert metrics(changed,usage,8,'qualification_early_stop')==original
    assert original['research_formula_version']=='research_metrics_v1.1' and original['formula_version']=='1.0'
    assert not original['success'] and 'citation_diagnostics_v1' not in original


def test_pinned_model_server_hash_is_not_confused_with_augmented_manifest(tmp_path,monkeypatch):
    import backend.app.token_counting as tc
    import backend.app.studies as studies
    payload=b'reviewed-fixture'; blobhash=hashlib.sha256(payload).hexdigest()
    root=tmp_path/'models'; blob=root/'blobs'/('sha256-'+blobhash)
    blob.parent.mkdir(parents=True); blob.write_bytes(payload)
    manifest=root/'manifests/registry.ollama.ai/library/qwen3.5/4b'
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps({'schemaVersion':2,'config':{'digest':'sha256:'+blobhash},'layers':[{'digest':'sha256:'+blobhash}]}))
    manifesthash=hashlib.sha256(manifest.read_bytes()).hexdigest()
    monkeypatch.setattr(tc,'MANIFEST_DIGEST',manifesthash); monkeypatch.setattr(tc,'GGUF_DIGEST',blobhash)
    artifact=model_artifact(tc.MODEL,manifest)
    assert artifact['sha256']==manifesthash and artifact['server_digest']==tc.MODEL_DIGEST
    class Client:
        def __init__(self,**kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self,*args): pass
        async def get(self,url):
            assert url.endswith('/api/tags')
            return SimpleNamespace(raise_for_status=lambda:None,json=lambda:{'models':[{'name':tc.MODEL,'digest':tc.MODEL_DIGEST}]})
    monkeypatch.setattr(httpx,'AsyncClient',Client)
    study=Study.__new__(Study); study.read=lambda:{'payload':{'model_artifacts':{tc.MODEL:artifact}}}
    asyncio.run(study.check_model_server({tc.MODEL}))
    artifact.pop('server_digest')
    with pytest.raises(ValueError,match='differs'): asyncio.run(study.check_model_server({tc.MODEL}))
