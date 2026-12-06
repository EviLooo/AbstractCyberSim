"""Development-only admission on saved evidence and mocked runs, never native/LLM."""
import asyncio
import copy
import json
from pathlib import Path
import shutil
from types import SimpleNamespace

import httpx
import pytest

from backend.app import development_calibration as dc
from backend.app.batches import Batch
from backend.app.bridge import EngineBridge
from backend.app.evaluation import compare_research
from backend.app.evaluation_controls import EvaluationControls
from backend.app.storage import Store
from backend.app.studies import Study
from tests.research.test_evaluation_controls import FakeRun, policy, plan

pytestmark = pytest.mark.skipif(
    not (dc.WITNESS_ROOT/'evidence-checksums.json').is_file(),
    reason='Optional private development witness absent; see docs/research/STUDENT2_TEAM_HANDOFF.md')


@pytest.fixture(autouse=True)
def no_execution(monkeypatch):
    async def forbidden(*args,**kwargs): raise AssertionError('No model, metadata server or native engine may be contacted')
    monkeypatch.setattr(EngineBridge,'start',forbidden)
    monkeypatch.setattr(httpx.AsyncClient,'post',forbidden)
    monkeypatch.setattr(httpx.AsyncClient,'get',forbidden)
    monkeypatch.setattr('backend.app.providers.count_requests',forbidden)


@pytest.fixture
def prepared(tmp_path):
    store=Store(tmp_path/'calibration-store')
    binding=dc.DevelopmentCalibration.create(store)
    p=binding.plan()
    batch=Batch.create(store,p,split='development',calibration_id=binding.id,
                       evaluation_controls=p['evaluation_controls'])
    return binding,batch


class MockRun(FakeRun):
    behavior='normal'
    def __init__(self,cfg,store):
        super().__init__(cfg,store)
        self.store.write_json(self.directory/'config.json',cfg.model_dump())
    async def initialize(self):
        # Existing saved initial world, not a newly simulated world.
        source=dc.WITNESS_ROOT/'runs'/dc.WITNESS_RUN/'world.json'
        self.store.write_json(self.directory/'world.json',json.loads(source.read_text()))
        self.store.update(self.meta)
    async def stop(self):
        self.closed=True
        self.store.update(self.meta)


def authorization(batch,index=0):
    return {'authorize_job':batch.read()['jobs'][index]['job_id'],
            'authorization_reference':'MOCK USER AUTHORIZATION FOR ONE EPISODE ONLY'}


def test_preview_has_only_four_development_jobs_and_no_approval():
    p=dc.preview()
    assert p['execution_mode']=='development_calibration' and p['split']=='development'
    assert p['eligible_for_final_study'] is False and p['max_episodes']==4
    assert p['world_reference']['world_id']==dc.WORLD_ID
    assert p['source_compatibility']['original_source_fingerprint']==dc.WITNESS_SOURCE
    assert [(j['config']['cognition']['provider'],j['config']['team']['architecture']) for j in p['jobs']]==[
        ('scripted','hierarchy'),('scripted','swarm'),('ollama','hierarchy'),('ollama','swarm')]
    assert p==dc.preview() and p['evaluation_controls']['review_reference'] is None
    c=EvaluationControls.model_validate(p['evaluation_controls']); c.verify_jobs(p['jobs'])
    for job in p['jobs']:
        cfg=job['config']
        assert job['cell_id']=='dev-investigate-2' and cfg['schedule']['max_ticks']==180
        assert cfg['cognition']['timeout_seconds']==300 and cfg['cognition']['max_team_tokens']==40000
        assert cfg['resources']['team_access_attempts']==12 and cfg['team']['workers']==2
    assert not any(name in json.dumps(p['jobs']) for name in ('final_score','witness','research_truth','original_witness_root'))


@pytest.mark.parametrize('setting',['no_authorization','blank_reference','all_jobs','retry','out_of_order'])
def test_individual_authorization_is_mandatory_and_exact(prepared,setting):
    _,batch=prepared; kwargs=authorization(batch)
    if setting=='no_authorization': kwargs={}
    if setting=='blank_reference': kwargs['authorization_reference']=' '
    if setting=='all_jobs': kwargs['max_jobs']=4
    if setting=='retry': kwargs['technical_retries']=1
    if setting=='out_of_order': kwargs=authorization(batch,1)
    with pytest.raises(ValueError): asyncio.run(batch.execute(run_factory=MockRun,**kwargs))
    assert not any(j['attempts'] for j in batch.read()['jobs'])


def test_first_baseline_needs_no_ollama_and_cannot_automatically_run_second(prepared,monkeypatch):
    binding,batch=prepared
    async def forbidden(*args): raise AssertionError('Baseline must not probe model service for future Qwen jobs')
    monkeypatch.setattr(dc.DevelopmentCalibration,'check_model_server',forbidden)
    state=asyncio.run(batch.execute(run_factory=MockRun,**authorization(batch)))
    assert state['status']=='paused'
    assert [len(j['attempts']) for j in state['jobs']]==[1,0,0,0]
    assert state['jobs'][0]['attempts'][0]['metrics']=={'success':False}
    with pytest.raises(ValueError,match='unattempted'):
        asyncio.run(batch.execute(run_factory=MockRun,**authorization(batch)))
    second=asyncio.run(batch.execute(run_factory=MockRun,**authorization(batch,1)))
    assert [len(j['attempts']) for j in second['jobs']]==[1,1,0,0]
    with pytest.raises(ValueError,match='authorization'):
        asyncio.run(batch.execute(run_factory=MockRun,**authorization(batch,2)))
    assert [len(j['attempts']) for j in batch.read()['jobs']]==[1,1,0,0]
    assert dc.DevelopmentCalibration.create(batch.store).id==binding.id


def test_all_four_are_individually_admitted_with_explicit_live_flag_and_mock_only(prepared,monkeypatch):
    _,batch=prepared; checked=[]
    async def model_metadata(self,models): checked.append(models)
    monkeypatch.setattr(dc.DevelopmentCalibration,'check_model_server',model_metadata)
    for index in range(4):
        state=asyncio.run(batch.execute(run_factory=MockRun,allow_live=index>=2,**authorization(batch,index)))
        assert sum(len(j['attempts']) for j in state['jobs'])==index+1
    assert state['status']=='completed' and checked==[{'qwen3.5:4b'},{'qwen3.5:4b'}]
    with pytest.raises(ValueError): asyncio.run(batch.execute(run_factory=MockRun,allow_live=True,**authorization(batch,3)))


@pytest.mark.parametrize('field',['split','freeze','config','scope','controls'])
def test_development_binding_cannot_be_widened(prepared,field):
    binding,batch=prepared; p=binding.plan(); kwargs={'split':'development','calibration_id':binding.id,'evaluation_controls':p['evaluation_controls']}
    if field=='split': kwargs['split']='test'
    if field=='freeze': kwargs['freeze_id']='a'*32
    if field=='config': p['jobs'][0]['config']['scenario']['research']['credential_variant']='invalid'
    if field=='scope': p['jobs']=p['jobs'][:2]
    if field=='controls': kwargs['evaluation_controls']['execution_seconds']+=1
    with pytest.raises(ValueError): Batch.create(batch.store,p,**kwargs)


def test_sources_after_binding_are_immutable_and_native_source_drift_rejects_old_witness(prepared,monkeypatch):
    binding,batch=prepared
    original=dc.source_manifest()
    changed=dict(original); changed['packages/engine_worker/cc4/research/compiler.py']='changed'
    monkeypatch.setattr(dc,'source_manifest',lambda:changed)
    with pytest.raises(ValueError,match='world/policy/provider'): dc.load_witness()
    with pytest.raises(ValueError,match='sources/dependencies'): binding.check_sources()
    with pytest.raises(ValueError): asyncio.run(batch.execute(run_factory=MockRun,**authorization(batch)))


def test_corrupt_copy_of_witness_is_rejected_without_altering_original(tmp_path):
    copy_root=tmp_path/'witness-copy'; shutil.copytree(dc.WITNESS_ROOT,copy_root)
    (copy_root/'runs'/dc.WITNESS_RUN/'qualification.json').write_text('{}')
    with pytest.raises(ValueError,match='evidence changed'): dc.load_witness(copy_root)


def test_native_dispatch_keeps_supervisor_and_development_authorization(prepared,monkeypatch):
    import backend.app.batch_supervision as bs
    binding,batch=prepared; calls=[]
    async def supervised(store,batch_id,job,attempt,controls,**kwargs):
        calls.append(kwargs)
        assert kwargs['calibration_id']==binding.id and kwargs['split']=='development' and kwargs['freeze_id'] is None
        assert kwargs['authorization']['job_id']==job['job_id']
        assert attempt['authorization']==kwargs['authorization']
        assert controls.execution_seconds==880 and controls.max_provider_requests==64
        assert controls.cleanup_seconds==controls.evidence_seconds==10
        return {'status':'completed','termination_reason':'tick_limit','metrics':{'success':False},
                'evaluation_supervision':{'mocked':True}},False
    monkeypatch.setattr(bs,'supervise_episode',supervised)
    state=asyncio.run(batch.execute(**authorization(batch)))
    assert len(calls)==1 and [len(j['attempts']) for j in state['jobs']]==[1,0,0,0]


def test_worker_and_parent_tag_development_even_after_early_stop(prepared,monkeypatch):
    import backend.app.batch_supervision as bs
    binding,batch=prepared; job=batch.read()['jobs'][0]
    from uuid import uuid4
    attempt={'id':uuid4().hex,'run_id':uuid4().hex}
    def watchdog(*args,**kwargs): return {'status':'watchdog_timeout','returncode':124}
    monkeypatch.setattr('tools.pilot_watchdog.supervise',watchdog)
    meta,_=asyncio.run(bs.supervise_episode(batch.store,batch.id,job,attempt,
        EvaluationControls.model_validate(binding.plan()['evaluation_controls']),
        split='development',calibration_id=binding.id,authorization={'reference':'MOCK'}))
    assert meta['purpose']==meta['execution_mode']==dc.MODE and meta['split']=='development'
    assert meta['development_only'] and meta['eligible_for_final_study'] is False
    assert 'freeze_id' not in meta and 'freeze_purpose' not in meta


def test_supervised_child_uses_saved_world_and_never_passes_witness_to_cognition(prepared,monkeypatch,tmp_path):
    import backend.app.batch_supervision as bs
    from backend.app.storage import digest
    from uuid import uuid4
    binding,batch=prepared; job=batch.read()['jobs'][0]
    run_id=uuid4().hex; controls=EvaluationControls.model_validate(binding.plan()['evaluation_controls'])
    auth={**authorization(batch),'job_id':job['job_id'],'reference':'MOCK ONE JOB','calibration_id':binding.id,
          'controls_hash':digest(controls.model_dump()),'source_manifest_hash':digest(binding.read()['payload']['sources'])}
    d={'config':job['config'],'controls':controls.model_dump(),'source_fingerprint':bs.source_fingerprint(),
        'supervision_sources':bs.supervision_sources(),'store':str(batch.store.root),'run_id':run_id,
        'batch_id':batch.id,'job_id':job['job_id'],'attempt_id':uuid4().hex,'pair_key':job['pair_key'],
        'split':'development','calibration_id':binding.id,'authorization':auth}
    class Child(MockRun):
        def __init__(self,cfg,store,run_id=None): super().__init__(cfg,store)
    monkeypatch.setattr(bs,'Run',Child)
    asyncio.run(bs._episode(d,tmp_path))
    # Find the explicit mocked child result; no actual native Runtime exists.
    child=json.loads((tmp_path/'episode-result.json').read_text())
    meta=batch.store.get(child['run_id'])
    assert meta['purpose']==dc.MODE and meta['split']=='development' and meta['calibration_id']==binding.id
    assert 'freeze_id' not in meta and 'freeze_purpose' not in meta
    assert (batch.store.path(child['run_id'])/'development-binding.json').exists()
    assert meta['evaluation_receipt']['usage']['calls']==0
    bad=copy.deepcopy(d); bad['authorization']['job_id']='wrong'
    with pytest.raises(ValueError,match='individual authorization'): asyncio.run(bs._episode(bad,tmp_path))


def test_final_study_analysis_and_freeze_reject_promotion(prepared):
    _,batch=prepared
    meta={'id':'fixture','profile':'enterprise_cc4_research','status':'completed','purpose':'evaluation',
        'manual_intervention':False,'freeze_id':'fake','freeze_purpose':'proposed_study',
        'feasibility_status':'native_witness_validated','architecture':'hierarchy',**dc.tags('a'*32)}
    meta['purpose']='evaluation'  # Even copied final-study labels cannot override development provenance.
    result=compare_research([meta])
    assert result['eligible_episodes']==0 and 'DEVELOPMENT' in result['excluded'][0]['reason']
    assert result['formula_version']=='research_comparison_v1'
    state=asyncio.run(batch.execute(run_factory=MockRun,**authorization(batch)))
    rid=state['jobs'][0]['attempts'][0]['run_id']
    with pytest.raises(ValueError,match='promoted'):
        Study.create(batch.store,{'name':'forbidden promotion','worlds':[{'run_id':rid,'split':s} for s in ('test','validation','development')]})


def test_original_final_gate_still_rejects_unfrozen_live_jobs_and_partial_study(tmp_path):
    store=Store(tmp_path)
    batch=Batch.create(store,plan(live=True),evaluation_controls=policy().model_dump())
    with pytest.raises(ValueError,match='proposed study'): asyncio.run(batch.execute(allow_live=True,run_factory=MockRun))
    from backend.app.studies import FreezeRequest
    with pytest.raises(ValueError): FreezeRequest.model_validate({'name':'not a study','worlds':[{'run_id':'a'*32,'split':'development'}]})


def test_resume_records_interrupted_attempt_and_moves_to_separately_authorized_job(prepared):
    _,batch=prepared
    asyncio.run(batch.execute(run_factory=MockRun,**authorization(batch)))
    state=batch.read(); first=state['jobs'][0]; attempt=first['attempts'][0]
    first['status']='running';attempt['status']='running'
    # Seed a crash-window pre-dispatch reservation; it must not be free on resume.
    folder=batch.store.path(attempt['run_id'])
    (folder/'evaluation-provider-journal.jsonl').write_text(json.dumps({'sequence':1,'actor':'Coordinator','role':'coordinator',
        'reserved_tokens':1546,'format_repair':False})+'\n')
    batch.store.write_json(batch.path,state)
    resumed=asyncio.run(batch.execute(run_factory=MockRun,**authorization(batch,1)))
    assert len(resumed['jobs'][0]['attempts'])==len(resumed['jobs'][1]['attempts'])==1
    assert resumed['jobs'][0]['attempts'][0]['status']=='interrupted'
    assert resumed['jobs'][0]['attempts'][0]['metrics']['unknown_usage_calls']==1
    assert resumed['jobs'][0]['attempts'][0]['metrics']['charged_tokens']==1546


def test_cli_preview_is_read_only(monkeypatch,capsys):
    from backend.app import cli
    monkeypatch.setattr(cli,'arguments',lambda:SimpleNamespace(command='calibration-preview',witness_root=None))
    monkeypatch.setattr(cli,'Store',lambda *args:pytest.fail('Preview cannot create a queue'))
    cli.main(); result=json.loads(capsys.readouterr().out)
    assert result['max_episodes']==4 and result['authorization_status']=='individual_episode_authorization_required'
