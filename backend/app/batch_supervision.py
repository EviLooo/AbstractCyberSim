"""One contained episode for the existing Batch queue; never a second scheduler."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
import threading
import time

from backend.app.evaluation_controls import EvaluationControls, EvaluationSession
from backend.app.runs import Run, TERMINAL, source_fingerprint
from backend.app.settings import ROOT
from backend.app.storage import Store, digest, now
from packages.contracts.models import EpisodeConfig


def _rows(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()] if path.exists() else []


def recover_usage(directory, config):
    """Reconcile settled transcripts with BEFORE-dispatch reservations after kill.

    A reservation without settlement is not proof HTTP completed or even began.
    It is conservatively charged, not represented as measured model usage.
    """
    usage = {'provider':config.cognition.provider,'scripted_policy':config.cognition.scripted_policy,
        'is_llm':config.cognition.provider=='ollama','calls':0,'charged_tokens':0,
        'unknown_usage_calls':0,'provider_failures':0,'provider_refusals':0,
        'prompt_hashes':{},'per_actor_usage':{}}
    try:
        journal = _rows(directory/'evaluation-provider-journal.jsonl')
        settled = {r['evaluation_request_sequence']:r for r in _rows(directory/'provider-transcripts.jsonl')
                   if r.get('dispatched') and 'evaluation_request_sequence' in r}
        if len({r['sequence'] for r in journal}) != len(journal) or set(settled)-{r['sequence'] for r in journal}:
            raise ValueError('Missing/duplicate dispatch reservation')
        pending = 0
        known_actual, unknown_reserved = 0, 0
        for reservation in journal:
            row = settled.get(reservation['sequence'])
            unknown = row is None or row.get('usage_status')=='unknown_reserved'
            amount = reservation['reserved_tokens'] if row is None else row['charged_tokens']
            if type(amount) is not int or amount < 0:
                raise ValueError('Invalid usage record')
            pending += int(row is None)
            known_actual += 0 if unknown else amount
            unknown_reserved += amount if unknown else 0
            usage['calls'] += 1
            usage['charged_tokens'] += amount
            usage['unknown_usage_calls'] += int(unknown)
            usage['provider_failures'] += int(row is None or bool(row.get('error')))
            usage['provider_refusals'] += int(bool(row and row.get('response',{}).get('message',{}).get('refusal')))
            actor = usage['per_actor_usage'].setdefault(reservation['actor'],
                {'role':reservation['role'],'calls':0,'charged_tokens':0,'repair_calls':0})
            actor['calls'] += 1; actor['charged_tokens'] += amount
            actor['repair_calls'] += int(reservation['format_repair'])
            if row:
                usage['prompt_hashes'][row['role']] = row['prompt_hash']
        return usage, {'known_actual_tokens':known_actual,'unknown_reserved_tokens':unknown_reserved,
            'unsettled_dispatch_reservations':pending,
            'call_count_kind':'conservative_dispatch_attempts' if pending else 'settled_dispatches',
            'accounting_evidence':'complete'}
    except (KeyError, ValueError, OSError, TypeError) as exc:
        # Partial journal write on termination must never be interpreted as free.
        usage.update(charged_tokens=config.cognition.max_team_tokens,unknown_usage_calls=1,provider_failures=1)
        return usage, {'known_actual_tokens':None,'unknown_reserved_tokens':config.cognition.max_team_tokens,
            'call_count_kind':'unknown','accounting_evidence':'incomplete_full_budget_reserved','error':str(exc)}


def worker_command(request):
    return [sys.executable,'-B',str(ROOT/'tools/run_evaluation_episode.py'),str(request)]


def supervision_sources():
    return {name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in
            ('tools/pilot_watchdog.py','tools/run_evaluation_episode.py')}


async def _episode(descriptor, root):
    started = time.monotonic()
    cfg = EpisodeConfig.model_validate(descriptor['config'])
    controls = EvaluationControls.model_validate(descriptor['controls'])
    if (descriptor['source_fingerprint'] != source_fingerprint()
            or descriptor['supervision_sources'] != supervision_sources()):
        raise ValueError('Source changed after supervised episode preparation')
    store = Store(Path(descriptor['store']))
    calibration = None
    calibrated_world = None
    if descriptor.get('calibration_id'):
        from backend.app.development_calibration import DevelopmentCalibration, tags
        if descriptor.get('freeze_id') or descriptor.get('split')!='development':
            raise ValueError('Development worker cannot acquire final-study eligibility')
        calibration=DevelopmentCalibration(store,descriptor['calibration_id'])
        calibrated_world=calibration.bind(cfg.model_dump(),'development')
        auth=descriptor.get('authorization') or {}
        p=calibration.read()['payload']
        if (auth.get('calibration_id')!=calibration.id or auth.get('job_id')!=descriptor['job_id']
                or not any(j['job_id']==descriptor['job_id'] and j['config']==cfg.model_dump() for j in p['jobs'])
                or auth.get('controls_hash')!=digest(controls.model_dump())
                or p['evaluation_controls']!=controls.model_dump()
                or auth.get('source_manifest_hash')!=digest(p['sources'])
                or not str(auth.get('reference','')).strip()):
            raise ValueError('Supervised development episode lacks its exact individual authorization')
    run = Run(cfg,store,run_id=descriptor['run_id'])
    session = EvaluationSession(run,controls,started)
    run.meta.update(batch_id=descriptor['batch_id'],job_id=descriptor['job_id'],
                    attempt_id=descriptor['attempt_id'],pair_key=descriptor['pair_key'],
                    replicate=descriptor.get('replicate',0))
    if calibration:
        run.meta.update(tags(calibration.id),authorization=descriptor['authorization'])
    store.update(run.meta)
    try:
        frozen_world = calibrated_world
        if descriptor.get('freeze_id'):
            from backend.app.studies import Study
            study = Study(store,descriptor['freeze_id'])
            frozen_world = study.bind(cfg.model_dump(),descriptor['split'])
        await session.call(run.initialize)
        if frozen_world:
            native = json.loads((run.directory/'world.json').read_text(encoding='utf-8'))
            if digest(native) != frozen_world['technical_world_hash']:
                raise ValueError('Actual materialized world differs from frozen paired world')
            if not calibration:
                run.meta.update(freeze_id=descriptor['freeze_id'],split=descriptor['split'],
                    freeze_purpose=study.read()['payload']['purpose'])
            run.meta['causal_world_hash']=frozen_world['causal_world_hash']
            store.write_json(run.directory/('development-binding.json' if calibration else 'freeze-binding.json'),{
                **({'calibration_id':calibration.id} if calibration else {'freeze_id':descriptor['freeze_id']}),
                'split':descriptor['split'],'technical_world_hash':digest(native),
                'causal_world_hash':frozen_world['causal_world_hash']})
        run.meta['status']='running'
        store.update(run.meta)
        while run.meta['status'] not in TERMINAL:
            await session.call(run.advance)
    except BaseException as exc:
        if isinstance(exc,asyncio.CancelledError): session.reason='supervisor_or_caller_cancelled'
        if run.meta['status'] not in TERMINAL:
            run.meta.update(status='errored',termination_reason='batch_execution_error',
                            error=str(exc),error_type=type(exc).__name__)
    finally:
        await session.close()
        store.update(run.meta)
        store.write_json(root/'episode-result.json',{'run_id':run.id,'status':run.meta['status'],
            'reason':run.meta['termination_reason'],'controls_hash':digest(controls.model_dump())})


def worker_main(request):
    # Identical GO contract to the existing pilot watchdog: no Run/engine/HTTP
    # construction is permitted until Windows Job Object assignment succeeds.
    if sys.stdin.readline().strip() != 'GO':
        raise RuntimeError('A gated Windows Job Object supervisor is required')
    request=Path(request).resolve()
    descriptor=json.loads(request.read_text(encoding='utf-8'))
    if digest(descriptor['payload']) != descriptor['sha256']:
        raise ValueError('Supervised episode descriptor changed')
    asyncio.run(_episode(descriptor['payload'],request.parent))


async def supervise_episode(store, batch_id, job, attempt, controls, *, freeze_id=None, split=None, stopping=lambda:False,
                            calibration_id=None, authorization=None):
    """Parent stays outside the owned job. Cancellation signals the watchdog."""
    from tools.pilot_watchdog import supervise
    outer_started=time.monotonic()
    root=store.root/'batches'/batch_id/'supervision'/attempt['id']
    root.mkdir(parents=True,exist_ok=False)
    payload={'store':str(store.root.resolve()),'batch_id':batch_id,'job_id':job['job_id'],
        'run_id':attempt['run_id'],'attempt_id':attempt['id'],'pair_key':job['pair_key'],
        'replicate':job.get('replicate',0),'config':job['config'],'controls':controls.model_dump(),
        'freeze_id':freeze_id,'split':split,'source_fingerprint':source_fingerprint(),
        'supervision_sources':supervision_sources()}
    if calibration_id:
        payload.update(calibration_id=calibration_id,authorization=authorization)
    request=root/'request.json'
    store.write_json(request,{'payload':payload,'sha256':digest(payload)})
    cancelled=threading.Event()
    def cancellation():
        return 'parent_cancelled' if cancelled.is_set() else 'batch_stop' if stopping() else None
    total=controls.execution_seconds+controls.cleanup_seconds+controls.evidence_seconds
    task=asyncio.create_task(asyncio.to_thread(supervise,worker_command(request),root,
        # Outer kill at the execution boundary; the remaining allocation is
        # for job reaping and parent evidence, not more model/native execution.
        max_seconds=total,evidence_seconds=controls.cleanup_seconds+controls.evidence_seconds,
        cancel_check=cancellation))
    was_cancelled=False
    try:
        record=await asyncio.shield(task)
    except asyncio.CancelledError:
        was_cancelled=True; cancelled.set()
        try: record=await asyncio.shield(task)
        except Exception: record={'status':'supervisor_error'}
    except Exception:
        path=root/'supervisor-result.json'
        record=json.loads(path.read_text()) if path.exists() else {'status':'supervisor_error'}
    cfg=EpisodeConfig.model_validate(job['config'])
    try:
        meta=store.get(attempt['run_id'])
    except KeyError:
        meta={'id':attempt['run_id'],'status':'initializing','tick':0,'purpose':'evaluation',
            'architecture':cfg.team.architecture,'workers':cfg.team.workers,'manual_intervention':False,
            'profile':cfg.scenario.profile,'created_at':now(),'termination_reason':None}
        store.write_json(store.path(meta['id'])/'config.json',cfg.model_dump())
        store.update(meta)
    usage, accounting=recover_usage(store.path(meta['id']),cfg)
    if calibration_id:
        from backend.app.development_calibration import tags
        meta.update(tags(calibration_id),authorization=authorization)
        # Store.interrupt reloads metadata. Preserve development provenance even
        # when the child died before it could write any tagged metadata itself.
        store.update(meta)
    normal=(record.get('status')=='child_exited' and record.get('returncode')==0
            and meta['status'] in TERMINAL and not record.get('deadline_exceeded'))
    if not normal:
        reason=('batch_stop' if record.get('reason')=='batch_stop' else
            'supervisor_or_caller_cancelled' if was_cancelled else
            'suspended_or_interrupted' if record.get('status')=='SUSPENDED_OR_INTERRUPTED' else
            'episode_supervisor_deadline' if record.get('status')=='watchdog_timeout' else 'episode_supervisor_error')
        # Preserve unfinished native action evidence without claiming completion.
        meta=store.interrupt(meta['id'],reason)
    if accounting['accounting_evidence']!='complete':
        meta.update(status='errored',termination_reason='accounting_evidence_incomplete')
    elif normal and accounting['unsettled_dispatch_reservations']:
        meta.update(status='errored',termination_reason='unsettled_provider_usage')
    frames=[store.frame(meta['id'],tick) for tick in range(meta['tick']+1)] if (store.path(meta['id'])/'frames/000000.json').exists() else []
    if frames:
        from backend.app.evaluation import metrics
        meta['metrics']=metrics(frames,usage,cfg.schedule.max_ticks,meta.get('termination_reason'))
    else:
        meta['metrics']=usage
    receipt={'version':'batch_supervision_v1','supervisor':record,'usage':usage,'accounting':accounting,
        'controls_hash':digest(controls.model_dump()),'evidence_root':str(root),
        'classification_authority':'parent supervisor; child completion alone is insufficient',
        'scientific_retry':False,'external_ollama_process_contained':False,
        'parent_evidence_io':'measured_best_effort_not_OS_preemptible',
        'total_elapsed_before_parent_receipt_seconds':time.monotonic()-outer_started}
    meta['evaluation_supervision']=receipt
    store.update(meta)
    store.write_json(root/'parent-receipt.json',receipt)
    if time.monotonic()-outer_started > total:
        meta.update(status='errored',termination_reason='parent_evidence_deadline_overrun')
        receipt['parent_evidence_deadline_overrun']=True
        store.update(meta)
        store.write_json(root/'parent-receipt.json',receipt)
    return meta, was_cancelled
