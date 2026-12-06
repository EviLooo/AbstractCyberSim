"""Mocked episodes and inert Windows process trees only; no inference/native run."""
import asyncio
import copy
import io
import json
import os
import sys
import time
import uuid

import pytest

from backend.app import batch_supervision as bs
from backend.app.batches import Batch
from backend.app.storage import Store, digest
from backend.app.paired_world_audit import audit_pairs, saved_witnesses
from tests.research.test_evaluation_controls import draft, plan, policy, ROOT
from tests.research.test_pilot_watchdog import mocked_supervisor, process_is_running
from tools.pilot_watchdog import supervise


def descriptor():
    job=plan(live=True)['jobs'][0]
    attempt={'id':uuid.uuid4().hex,'run_id':uuid.uuid4().hex}
    return job,attempt


def test_go_is_required_before_even_reading_descriptor(monkeypatch):
    monkeypatch.setattr(sys,'stdin',io.StringIO(''))
    with pytest.raises(RuntimeError,match='gated'): bs.worker_main('does-not-exist.json')


def test_changed_worker_descriptor_fails_before_run(tmp_path,monkeypatch):
    request=tmp_path/'request.json'
    request.write_text(json.dumps({'payload':{'changed':True},'sha256':'incorrect'}))
    monkeypatch.setattr(sys,'stdin',io.StringIO('GO\n'))
    with pytest.raises(ValueError,match='descriptor changed'): bs.worker_main(request)


def test_reserved_run_id_cannot_overwrite_existing_evidence(tmp_path):
    from backend.app.runs import Run
    from packages.contracts.models import EpisodeConfig
    store=Store(tmp_path); identity=uuid.uuid4().hex
    path=store.path(identity); path.mkdir(parents=True); sentinel=path/'untouched.txt'; sentinel.write_text('original')
    with pytest.raises(FileExistsError): Run(EpisodeConfig.model_validate(plan()['jobs'][0]['config']),store,run_id=identity)
    assert sentinel.read_text()=='original' and list(path.iterdir())==[sentinel]


def test_study_rejects_mismatched_witness_before_freeze(tmp_path):
    from backend.app.studies import Study
    from backend.app.runs import source_fingerprint
    # Explicitly synthetic witness metadata; no actual qualification is claimed.
    source=next((r for r in saved_witnesses(ROOT) if r['config']['scenario']['research']['recipe']=='investigate'),None)
    if source is None:
        pytest.skip('Optional saved native world absent; see docs/research/STUDENT2_TEAM_HANDOFF.md')
    cfg=plan()['jobs'][0]['config']; identity=uuid.uuid4().hex; store=Store(tmp_path); directory=store.path(identity)
    store.write_json(directory/'config.json',cfg)
    store.write_json(directory/'world.json',source['world'])
    store.write_json(directory/'qualification.json',{'status':'native_witness_validated','world_id':'wrong-world'})
    store.update({'id':identity,'code_fingerprint':source_fingerprint(),'feasibility_status':'native_witness_validated',
                  'world_id':source['world']['world_id'],'config_hash':digest(cfg)})
    with pytest.raises(ValueError,match='identity do not match'):
        Study.create(store,{'name':'mock mismatched witness','worlds':[
            {'run_id':identity,'split':split} for split in ('development','validation','test')]})
    assert not (tmp_path/'studies').exists()


@pytest.mark.parametrize('initial_stop',[False,True])
def test_watchdog_external_stop_closes_job_without_power_change(tmp_path,monkeypatch,initial_stop):
    events=mocked_supervisor(monkeypatch,[(0,0),(0,0),(.1,.1)])
    counts=[0]
    def stopping():
        counts[0]+=1
        return 'batch_stop' if initial_stop or counts[0]>1 else None
    record=supervise(['mock'],tmp_path,cancel_check=stopping)
    assert record['status']=='SUSPENDED_OR_INTERRUPTED' and record['reason']=='batch_stop'
    assert 'job_terminated' in events and 'job_closed' in events and 'power_acquired' not in events


def write_reservations(directory):
    directory.mkdir(parents=True,exist_ok=True)
    rows=[{'sequence':1,'actor':'Coordinator','role':'coordinator','reserved_tokens':1546,'format_repair':False},
          {'sequence':2,'actor':'Red_0','role':'worker','reserved_tokens':1546,'format_repair':True}]
    (directory/'evaluation-provider-journal.jsonl').write_text('\n'.join(json.dumps(r) for r in rows))
    completed={'evaluation_request_sequence':1,'actor':'Coordinator','role':'coordinator',
        'prompt_hash':'fixture','charged_tokens':14,'dispatched':True,'input':{},'response':{}}
    (directory/'provider-transcripts.jsonl').write_text(json.dumps(completed)+'\n')


def test_kill_recovery_charges_pending_repair_and_coordinator_without_inventing_actual_usage(tmp_path):
    from packages.contracts.models import EpisodeConfig
    write_reservations(tmp_path)
    usage,evidence=bs.recover_usage(tmp_path,EpisodeConfig.model_validate(plan(live=True)['jobs'][0]['config']))
    assert usage['charged_tokens']==1560 and usage['unknown_usage_calls']==1 and usage['calls']==2
    assert evidence['known_actual_tokens']==14 and evidence['unknown_reserved_tokens']==1546
    assert evidence['call_count_kind']=='conservative_dispatch_attempts'
    assert usage['per_actor_usage']['Coordinator']['charged_tokens']==14
    assert usage['per_actor_usage']['Red_0']['repair_calls']==1


def test_partial_killed_journal_is_not_treated_as_free(tmp_path):
    from packages.contracts.models import EpisodeConfig
    (tmp_path/'evaluation-provider-journal.jsonl').write_text('{partial')
    usage,evidence=bs.recover_usage(tmp_path,EpisodeConfig.model_validate(plan(live=True)['jobs'][0]['config']))
    assert usage['charged_tokens']==40000 and usage['unknown_usage_calls']
    assert evidence['known_actual_tokens'] is None and evidence['call_count_kind']=='unknown'


def test_parent_timeout_overrides_child_completion_and_accounts_unknown(tmp_path,monkeypatch):
    store=Store(tmp_path); job,attempt=descriptor(); controls=policy()
    def watchdog(command,root,**kwargs):
        assert kwargs['max_seconds']==2.2 and kwargs['evidence_seconds']==.2
        assert not kwargs.get('keep_awake',False)
        store.update({'id':attempt['run_id'],'status':'completed','tick':0,'termination_reason':'mission_success'})
        write_reservations(store.path(attempt['run_id']))
        return {'status':'watchdog_timeout','returncode':124}
    monkeypatch.setattr('tools.pilot_watchdog.supervise',watchdog)
    meta,cancelled=asyncio.run(bs.supervise_episode(store,'a'*32,job,attempt,controls))
    assert not cancelled and meta['status']=='interrupted' and meta['termination_reason']=='episode_supervisor_deadline'
    assert meta['metrics']['unknown_usage_calls']==1
    assert not meta['evaluation_supervision']['scientific_retry']


def test_parent_evidence_overrun_is_explicit_not_a_success(tmp_path,monkeypatch):
    store=Store(tmp_path); job,attempt=descriptor()
    def watchdog(*args,**kwargs):
        return {'status':'watchdog_timeout','returncode':124}
    monkeypatch.setattr('tools.pilot_watchdog.supervise',watchdog)
    ticks=iter([0,1,10])
    monkeypatch.setattr(bs,'time',type('Clock',(),{'monotonic':staticmethod(lambda:next(ticks))}))
    meta,_=asyncio.run(bs.supervise_episode(store,'a'*32,job,attempt,policy()))
    assert meta['termination_reason']=='parent_evidence_deadline_overrun'
    assert meta['evaluation_supervision']['parent_evidence_deadline_overrun']


def test_caller_cancellation_reaches_independent_watchdog(tmp_path,monkeypatch):
    store=Store(tmp_path); job,attempt=descriptor(); stopped=[]
    def watchdog(command,root,**kwargs):
        deadline=time.monotonic()+2
        while not kwargs['cancel_check']():
            if time.monotonic()>deadline: raise AssertionError('Parent cancellation was lost')
            time.sleep(.001)
        stopped.append(True)
        return {'status':'SUSPENDED_OR_INTERRUPTED','reason':'parent_cancelled','returncode':124}
    monkeypatch.setattr('tools.pilot_watchdog.supervise',watchdog)
    async def check():
        task=asyncio.create_task(bs.supervise_episode(store,'a'*32,job,attempt,policy()))
        await asyncio.sleep(.03); task.cancel()
        return await task
    meta,cancelled=asyncio.run(check())
    assert stopped and cancelled and meta['termination_reason']=='supervisor_or_caller_cancelled'


def test_native_batch_path_always_dispatches_supervised_and_never_constructs_parent_run(tmp_path,monkeypatch):
    from backend.app.runs import Run
    calls=[]
    async def supervised(store,batch_id,job,attempt,controls,**kwargs):
        calls.append(attempt['id'])
        assert job['attempts'][0]['run_id']==attempt['run_id']
        return {'id':attempt['run_id'],'status':'completed','termination_reason':'tick_limit',
                'metrics':{'success':False},'evaluation_supervision':{'mocked':True}},False
    def forbidden(*args,**kwargs): raise AssertionError('Native Run cannot be constructed in queue parent')
    monkeypatch.setattr(bs,'supervise_episode',supervised)
    monkeypatch.setattr(Run,'__init__',forbidden)
    batch=Batch.create(Store(tmp_path),plan(),evaluation_controls=policy().model_dump())
    first=asyncio.run(batch.execute(max_jobs=1))
    assert first['status']=='paused' and len(calls)==1
    second=asyncio.run(batch.execute(max_jobs=1))
    assert second['status']=='completed' and len(calls)==2
    assert all(len(j['attempts'])==1 for j in second['jobs'])


@pytest.mark.skipif(os.name!='nt',reason='Windows Job Object containment')
@pytest.mark.parametrize('exit_early',[False,True],ids=['blocked-worker-and-two-helpers','orphan-helpers-on-worker-exit'])
def test_batch_adapter_contains_actual_inert_engine_and_tokenizer_fixture_tree(tmp_path,monkeypatch,exit_early):
    # The only launched code creates sleeping inert children, never CybORG/LLM.
    worker=("import sys,json,pathlib,subprocess,time; assert sys.stdin.readline().strip()=='GO'; "
        "p=pathlib.Path(sys.argv[1]); d=json.loads(p.read_text())['payload']; "
        "children=[subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']) for _ in range(2)]; "
        "(p.parent/'fixture-pids.json').write_text(json.dumps([c.pid for c in children])); "
        + ("sys.exit(0)" if exit_early else "time.sleep(60)"))
    monkeypatch.setattr(bs,'worker_command',lambda p:[sys.executable,'-c',worker,str(p)])
    store=Store(tmp_path); job,attempt=descriptor()
    meta,_=asyncio.run(bs.supervise_episode(store,'a'*32,job,attempt,
        policy(execution_seconds=1.5,cleanup_seconds=.2,evidence_seconds=.2)))
    receipt=meta['evaluation_supervision']; root=ROOT.__class__(receipt['evidence_root'])
    pids=json.loads((root/'fixture-pids.json').read_text())
    all_pids=[receipt['supervisor']['pid']]+pids
    until=time.monotonic()+3
    while any(process_is_running(pid) for pid in all_pids) and time.monotonic()<until:
        time.sleep(.02)
    assert all(not process_is_running(pid) for pid in all_pids)
    assert meta['status']=='interrupted'
    assert receipt['supervisor']['status']==('child_exited' if exit_early else 'watchdog_timeout')
    assert not receipt['supervisor']['idle_sleep_prevention_requested']


def test_new_journal_is_written_before_mock_http(tmp_path,monkeypatch):
    import httpx
    from backend.app.evaluation_controls import EvaluationCognition
    from backend.app.token_counting import result
    p=policy()
    async def count(requests): return [result(r,10) for r in requests]
    class Client:
        def __init__(self,**kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self,*args): pass
        async def post(self,*args,**kwargs):
            row=json.loads((tmp_path/'evaluation-provider-journal.jsonl').read_text())
            assert row['sequence']==1 and row['reserved_tokens']==1546
            raise RuntimeError('Synthetic transport failure after reservation')
    monkeypatch.setattr('backend.app.providers.count_requests',count)
    monkeypatch.setattr(httpx,'AsyncClient',Client)
    c=EvaluationCognition(p.cognition,tmp_path/'provider-transcripts.jsonl',p,float('inf'))
    with pytest.raises(RuntimeError): asyncio.run(c.worker('Red_0',{}, {'action':'Sleep'}))
    recovered,details=bs.recover_usage(tmp_path, __import__('packages.contracts.models',fromlist=['EpisodeConfig']).EpisodeConfig.model_validate(plan(live=True)['jobs'][0]['config']))
    assert recovered['charged_tokens']==c.used==1546
    assert details['unsettled_dispatch_reservations']==0


def test_saved_draft_audit_excludes_unwitnessed_cells_and_forced_linear_holdout():
    from backend.app.evaluation_controls import draft_matrix
    from backend.app.runs import source_fingerprint
    report=audit_pairs(draft_matrix(draft(),ROOT),saved_witnesses(ROOT),source_fingerprint=source_fingerprint(),root=ROOT)
    assert len(report['cells'])==14 and not report['heldout_ready']
    linear=next(r for r in report['cells'] if r['cell_id']=='heldout-candidate-linear-2')
    assert linear['status']=='CAUSAL_SPLIT_COLLISION_CONFIRMED_FROM_SOURCE'
    assert all(not r['ready_for_heldout'] for r in report['cells'])
    assert report['linear_override_confirmed']
    assert report==audit_pairs(draft_matrix(draft(),ROOT),saved_witnesses(ROOT),source_fingerprint=source_fingerprint(),root=ROOT)


def test_saved_witness_identity_and_source_must_match_before_native_pair_claim():
    from backend.app.evaluation_controls import draft_matrix
    from backend.app.runs import source_fingerprint
    plan_all=draft_matrix(draft(),ROOT)
    job=next(j for j in plan_all['jobs'] if j['cell_id']=='dev-investigate-2')
    original=next((r for r in saved_witnesses(ROOT) if r['config']['scenario']['research']['recipe']=='investigate'),None)
    if original is None:
        pytest.skip('Optional saved native world absent; see docs/research/STUDENT2_TEAM_HANDOFF.md')
    record=copy.deepcopy(original); record['config']=job['config']
    record['qualification'].update(status='native_witness_validated',world_id=record['world']['world_id'])
    record['metadata'].update(feasibility_status='native_witness_validated',config_hash=digest(record['config']),
                            world_id=record['world']['world_id'],code_fingerprint='synthetic-source')
    def audit(): return next(r for r in audit_pairs(plan_all,[record],source_fingerprint='synthetic-source',root=ROOT)['cells'] if r['cell_id']=='dev-investigate-2')
    assert audit()['status']=='WITNESSED_PAIR_CANDIDATE'  # Mock record only, not an actual qualification.
    record['qualification']['world_id']='wrong-world'
    assert audit()['status']=='MISSING_CURRENT_WITNESS'
