"""Saved sequential scheduling; construction/preview never executes episodes."""
import json
import re
import asyncio
import time
import uuid
from contextlib import contextmanager

from backend.app.runs import Run
from backend.app.storage import digest, now
from packages.contracts.models import EpisodeConfig


@contextmanager
def exclusive(path):
    """OS-managed lock releases on process exit, including an interrupted queue."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as handle:
        if handle.tell()==0:
            handle.write(b'0')
            handle.flush()
        handle.seek(0)
        try:
            import msvcrt
        except ImportError:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)
        else:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


class Batch:
    def __init__(self, store, batch_id):
        if not re.fullmatch(r'[a-f0-9]{32}', batch_id):
            raise ValueError('Invalid batch ID')
        self.store, self.id = store, batch_id
        self.directory = store.root/'batches'/batch_id
        self.path = self.directory/'queue.json'
        self.control = self.directory/'control.json'

    @classmethod
    def create(cls, store, plan, freeze_id=None, split=None, evaluation_controls=None, calibration_id=None):
        controls = None
        if evaluation_controls is not None:
            from backend.app.evaluation_controls import EvaluationControls
            controls = EvaluationControls.model_validate(evaluation_controls)
            controls.verify_jobs(plan['jobs'])
        if calibration_id:
            from backend.app.development_calibration import DevelopmentCalibration
            if freeze_id or split!='development' or controls is None:
                raise ValueError('Development calibration requires development split, shared controls, and no Study freeze')
            DevelopmentCalibration(store,calibration_id).verify_plan(plan['jobs'],controls)
        elif plan.get('execution_mode')=='development_calibration':
            raise ValueError('Development plan requires its explicit calibration binding')
        elif (freeze_id is None)!=(split is None) or split not in (None,'development','validation','test'):
            raise ValueError('A frozen queue requires both freeze ID and a valid split')
        if freeze_id:
            from backend.app.studies import Study
            study = Study(store,freeze_id)
        jobs, seen = [], set()
        for job in plan['jobs']:
            cfg = EpisodeConfig.model_validate(job['config']).model_dump()
            if cfg['purpose']!='evaluation' or job['job_id'] in seen:
                raise ValueError('Queue needs unique validated evaluation jobs')
            seen.add(job['job_id'])
            if freeze_id:
                study.bind(cfg,split)
            jobs.append(dict(job, config=cfg, status='pending', attempts=[]))
        identity_payload = {'version':'batch_v1','jobs':plan['jobs']}
        if controls:
            identity_payload['jobs'] = [{k:v for k,v in job.items() if k not in ('status','attempts')} for job in jobs]
            identity_payload['evaluation_controls'] = controls.model_dump()
        if freeze_id:
            identity_payload.update(freeze_id=freeze_id,split=split)
        if calibration_id:
            identity_payload.update(calibration_id=calibration_id,execution_mode='development_calibration',split='development')
        identity = digest(identity_payload)[:32]
        batch = cls(store, identity)
        if not batch.path.exists():
            store.write_json(batch.path, {'version':'batch_v1','id':identity,'plan_hash':digest(plan),
                                         'name':plan['name'],'created_at':now(),'status':'ready','jobs':jobs,
                                         'freeze_id':freeze_id,'split':split,
                                         **({'calibration_id':calibration_id,'execution_mode':'development_calibration',
                                             'eligible_for_final_study':False} if calibration_id else {}),
                                         **({'evaluation_controls':controls.model_dump()} if controls else {})})
            store.write_json(batch.control, {'stop':False})
        return batch

    def read(self):
        return json.loads(self.path.read_text(encoding='utf-8'))

    def request_stop(self):
        self.store.write_json(self.control, {'stop':True})

    def stopping(self):
        return json.loads(self.control.read_text(encoding='utf-8')).get('stop', False)

    async def execute(self, *, max_jobs=1, technical_retries=0, allow_live=False, run_factory=Run,
                      authorize_job=None, authorization_reference=None):
        if not 1<=max_jobs<=10000 or not 0<=technical_retries<=2:
            raise ValueError('Execution bounds out of range')
        with exclusive(self.directory/'executor.lock'):
            state = self.read()
            calibration = None
            authorization = None
            if state.get('calibration_id'):
                from backend.app.development_calibration import DevelopmentCalibration
                if state.get('freeze_id') or state.get('execution_mode')!='development_calibration' or state.get('split')!='development':
                    raise ValueError('Development calibration cannot use a Study or another split')
                calibration=DevelopmentCalibration(self.store,state['calibration_id'])
                calibration.check_sources()
                if (max_jobs!=1 or technical_retries or not authorize_job
                        or not authorization_reference or not authorization_reference.strip()):
                    raise ValueError('Authorize exactly one named development job with an explicit human reference; no retries')
                next_job=next((j for j in state['jobs'] if j['status'] not in ('completed','excluded') and not j['attempts']),None)
                if next_job is None or next_job['job_id']!=authorize_job:
                    raise ValueError('Authorization must name the next unattempted development job; completed attempts cannot rerun')
            elif authorize_job is not None or authorization_reference is not None:
                raise ValueError('Per-job development authorization does not replace the final-study gate')
            controls = None
            if state.get('evaluation_controls') is not None:
                from backend.app.evaluation_controls import EvaluationControls, EvaluationSession
                controls = EvaluationControls.model_validate(state['evaluation_controls'])
                original_jobs = [{k:v for k,v in j.items() if k not in ('status','attempts')} for j in state['jobs']]
                identity = {'version':'batch_v1','jobs':original_jobs,'evaluation_controls':controls.model_dump()}
                if state.get('freeze_id'):
                    identity.update(freeze_id=state['freeze_id'],split=state['split'])
                if calibration:
                    identity.update(calibration_id=calibration.id,execution_mode='development_calibration',split='development')
                if digest(identity)[:32] != self.id:
                    raise ValueError('Controlled queue contents changed; create a new reviewed queue')
                controls.verify_jobs(state['jobs'])
                if technical_retries or not calibration and (not controls.review_reference or not controls.review_reference.strip()):
                    raise ValueError('Controlled evaluation requires human review and zero automatic retries')
            if calibration:
                if controls is None: raise ValueError('Development calibration requires shared resource controls')
                calibration.verify_plan(state['jobs'],controls)
                authorization={'job_id':authorize_job,'calibration_id':calibration.id,
                    'controls_hash':digest(controls.model_dump()),'reference':authorization_reference,
                    'source_manifest_hash':digest(calibration.read()['payload']['sources'])}
            study = None
            if state.get('freeze_id'):
                from backend.app.studies import Study
                study = Study(self.store,state['freeze_id'])
                study.check_sources()
                if study.read()['payload']['purpose']=='proposed_study':
                    if controls is None:
                        raise ValueError('Proposed scientific studies require explicit shared evaluation controls')
                    if study.read()['payload']['protocol'].get('evaluation_controls') != controls.model_dump():
                        raise ValueError('Shared evaluation controls were not bound into the study protocol')
            if controls and not calibration and any(j['config']['cognition']['provider']=='ollama' for j in state['jobs']):
                if not study or study.read()['payload']['purpose'] != 'proposed_study':
                    raise ValueError('Controlled live evaluation requires a reviewed frozen proposed study')
            selected_jobs=[next_job] if calibration else state['jobs']
            if not allow_live and any(j['config']['cognition']['provider']!='scripted' for j in selected_jobs if j['status']!='completed'):
                raise ValueError('Live-provider execution requires separate explicit authorization')
            if study:
                models={j['config']['cognition']['model'] for j in state['jobs']
                        if j['status'] not in ('completed','excluded') and j['config']['cognition']['provider']=='ollama'}
                if models:
                    await study.check_model_server(models)
            if calibration:
                models={j['config']['cognition']['model'] for j in selected_jobs if j['config']['cognition']['provider']=='ollama'}
                if models: await calibration.check_model_server(models)
            self.store.write_json(self.control, {'stop':False})
            state.update(status='running', technical_retries=technical_retries, updated_at=now())
            self.store.write_json(self.path, state)
            completed = 0
            for job in state['jobs']:
                if job['status'] in ('completed','excluded'):
                    continue
                if completed>=max_jobs or self.stopping():
                    break
                # Native state cannot resume after an executor interruption.
                for attempt in job['attempts']:
                    if attempt['status']=='running':
                        attempt.update(status='interrupted', reason='executor_restart')
                        try:
                            metadata = self.store.interrupt(attempt['run_id'], 'executor_restart')
                        except KeyError:
                            if not controls:
                                raise
                            metadata = {}  # Parent exited before child initialization.
                        if calibration and metadata:
                            from backend.app.batch_supervision import recover_usage
                            usage,_=recover_usage(self.store.path(attempt['run_id']),EpisodeConfig.model_validate(job['config']))
                            metadata.setdefault('metrics',{}).update(usage)
                            self.store.update(metadata)
                        attempt.update(ended_at=now(), metrics=metadata.get('metrics', {}))
                if controls and job['attempts']:
                    # Scheduling resume is permitted; scientific episode retry is
                    # not. Retain interrupted attempts and move to untouched jobs.
                    job['status']='completed'
                    self.store.write_json(self.path, state)
                    continue
                if calibration and job['job_id']!=authorize_job:
                    continue
                if controls and isinstance(run_factory,type) and issubclass(run_factory,Run):
                    if run_factory is not Run:
                        raise ValueError('Supervised native evaluation requires canonical Run, not a substituted runtime')
                    from backend.app.batch_supervision import supervise_episode
                    attempt={'id':digest({'batch':self.id,'job':job['job_id'],'index':1})[:32],
                             'run_id':uuid.uuid4().hex,'status':'running','created_at':now()}
                    if calibration: attempt['authorization']=authorization
                    job['attempts'].append(attempt); job['status']='running'
                    self.store.write_json(self.path,state)
                    meta,cancelled=await supervise_episode(self.store,self.id,job,attempt,controls,
                        freeze_id=state.get('freeze_id'),split=state.get('split'),stopping=self.stopping,
                        **({'calibration_id':calibration.id,'authorization':authorization} if calibration else {}))
                    attempt.update(status=meta['status'],reason=meta.get('termination_reason'),ended_at=now(),
                        metrics=meta.get('metrics',{}),evaluation_supervision=meta['evaluation_supervision'])
                    job['status']='excluded' if meta.get('feasibility_status')=='unverified' else 'completed'
                    self.store.write_json(self.path,state)
                    completed+=1
                    if cancelled:
                        state.update(status='paused',updated_at=now()); self.store.write_json(self.path,state)
                        raise asyncio.CancelledError
                    if self.stopping():
                        break
                    continue
                failures = 0
                while True:
                    started = time.monotonic()
                    cfg = EpisodeConfig.model_validate(job['config'])
                    frozen_world = study.bind(cfg.model_dump(),state['split']) if study else None
                    if calibration: frozen_world=calibration.bind(cfg.model_dump(),'development')
                    run = run_factory(cfg, self.store)
                    session = EvaluationSession(run, controls, started) if controls else None
                    if calibration:
                        from backend.app.development_calibration import tags
                        run.meta.update(tags(calibration.id),authorization=authorization)
                    attempt = {'id':digest({'batch':self.id,'job':job['job_id'],'index':len(job['attempts'])+1})[:32],
                               'run_id':run.id,'status':'running','created_at':now()}
                    if calibration: attempt['authorization']=authorization
                    job['attempts'].append(attempt)
                    job['status']='running'
                    self.store.write_json(self.path, state)
                    try:
                        if session:
                            await session.call(run.initialize)
                        else:
                            await run.initialize()
                        if frozen_world:
                            native_world = json.loads((run.directory/'world.json').read_text(encoding='utf-8'))
                            if digest(native_world)!=frozen_world['technical_world_hash']:
                                raise ValueError('Actual materialized native world differs from freeze')
                            if not calibration:
                                run.meta.update(freeze_id=study.id,split=state['split'],
                                    freeze_purpose=study.read()['payload']['purpose'])
                            run.meta['causal_world_hash']=frozen_world['causal_world_hash']
                            self.store.write_json(run.directory/('development-binding.json' if calibration else 'freeze-binding.json'), {
                                **({'calibration_id':calibration.id} if calibration else {'freeze_id':study.id}),
                                'split':state['split'],'technical_world_hash':digest(native_world),
                                'causal_world_hash':frozen_world['causal_world_hash']})
                        run.meta.update(batch_id=self.id, job_id=job['job_id'], attempt_id=attempt['id'],
                                        pair_key=job['pair_key'],replicate=job.get('replicate',0),status='running')
                        if isinstance(run, Run):
                            self.store.update(run.meta)
                        while run.meta['status'] not in ('completed','errored','stopped','interrupted'):
                            if self.stopping():
                                if session:
                                    await session.call(run.stop)
                                else:
                                    await run.stop()
                                break
                            if session:
                                await session.call(run.advance)
                            else:
                                await run.advance()
                    except BaseException as exc:
                        if not isinstance(exc, Exception) and not (session and isinstance(exc, asyncio.CancelledError)):
                            raise
                        attempt['error']=str(exc)
                        if session and isinstance(exc, asyncio.CancelledError):
                            session.reason = 'supervisor_or_caller_cancelled'
                        if run.meta['status'] not in ('completed','errored','stopped','interrupted'):
                            run.meta.update(status='errored',termination_reason='batch_execution_error',error=str(exc))
                            if isinstance(run, Run):
                                from backend.app.evaluation import metrics
                                if run.frames:
                                    run.meta['metrics'] = metrics(run.frames, run.cognition.summary(),
                                        run.config.schedule.max_ticks, 'batch_execution_error')
                                self.store.update(run.meta)
                    finally:
                        if session:
                            await session.close()
                            if isinstance(run, Run):
                                self.store.update(run.meta)
                        else:
                            await run.stop()
                    reason = run.meta.get('termination_reason')
                    excluded = run.meta.get('feasibility_status')=='unverified'
                    stopped = self.stopping() or run.meta['status'] in ('stopped','interrupted')
                    technical = run.meta['status']=='errored' and not excluded
                    attempt.update(status=run.meta['status'], reason=reason, ended_at=now(),
                                   metrics=run.meta.get('metrics', {}))
                    if session:
                        attempt['evaluation_receipt'] = run.meta['evaluation_receipt']
                    job['status']='excluded' if excluded else 'pending' if stopped and not controls else 'completed'
                    self.store.write_json(self.path, state)
                    if session and session.reason == 'supervisor_or_caller_cancelled':
                        state.update(status='paused', updated_at=now())
                        self.store.write_json(self.path, state)
                        raise asyncio.CancelledError
                    if stopped or excluded or not technical or failures>=technical_retries:
                        break
                    failures += 1
                    job['status']='pending'
                if self.stopping():
                    break
                completed += 1
            state.update(status='completed' if all(j['status'] in ('completed','excluded') for j in state['jobs']) else 'paused', updated_at=now())
            self.store.write_json(self.path, state)
            return state
