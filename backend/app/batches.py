"""Saved bounded scheduling; construction/preview never executes episodes."""
import asyncio
import json
import re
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
    def create(cls, store, plan, freeze_id=None, split=None):
        if (freeze_id is None)!=(split is None) or split not in (None,'development','validation','test'):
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
        if freeze_id:
            identity_payload.update(freeze_id=freeze_id,split=split)
        identity = digest(identity_payload)[:32]
        batch = cls(store, identity)
        if not batch.path.exists() or batch.read().get('status')=='deleted':
            store.write_json(batch.path, {'version':'batch_v1','id':identity,'plan_hash':digest(plan),
                                         'name':plan['name'],'created_at':now(),'status':'ready','jobs':jobs,
                                         'freeze_id':freeze_id,'split':split,
                                         'planner_spec':plan.get('planner_spec')})
            store.write_json(batch.control, {'stop':False})
        elif plan.get('planner_spec'):
            state = batch.read()
            if state['status'] != 'running':
                state.update(name=plan['name'], planner_spec=plan['planner_spec'])
                store.write_json(batch.path, state)
        return batch

    def read(self):
        if not self.path.is_file():
            raise KeyError('Experiment queue not found')
        return json.loads(self.path.read_text(encoding='utf-8'))

    def request_stop(self, test_id=None):
        with exclusive(self.directory/'control.lock'):
            control=json.loads(self.control.read_text(encoding='utf-8')) if self.control.exists() else {}
            if test_id is None:
                control['stop']=True
            else:
                control['stopped_tests']=sorted(set(control.get('stopped_tests',[]))|{test_id})
            self.store.write_json(self.control,control)

    def stopping(self, test_id=None):
        control=json.loads(self.control.read_text(encoding='utf-8'))
        return control.get('stop',False) or test_id is not None and test_id in control.get('stopped_tests',[])

    def selected_jobs(self,state,test_id=None):
        selected=[j for j in state['jobs'] if test_id is None or j.get('test_id')==test_id]
        if test_id is not None and not selected:
            raise ValueError('Selected test is not in this saved queue')
        return selected

    def delete_test(self,test_id):
        """Trash only this test's saved runs. Active sibling jobs are preserved."""
        state=getattr(self,'active_state',None)
        if state is not None:
            return self._delete_test(state,test_id)
        with exclusive(self.directory/'executor.lock'):
            return self._delete_test(self.read(),test_id)

    def _delete_test(self,state,test_id):
        selected=self.selected_jobs(state,test_id)
        if state.get('freeze_id'):
            raise ValueError('Frozen study tests cannot be deleted here')
        if any(j['status']=='running' for j in selected):
            raise ValueError('This test is still stopping; wait for its current requests to finish')
        runs=self.store.list(scope='experiment',batch_id=self.id,test_id=test_id)
        if any(m.get('freeze_id') or m['status'] not in ('completed','stopped','errored','interrupted') for m in runs):
            raise ValueError('Stop this test before deleting its saved runs')
        ids={m['id'] for m in runs}
        for path in (self.store.root/'studies').glob('*/freeze.json'):
            study=json.loads(path.read_text(encoding='utf-8'))
            if any(w.get('source_run_id') in ids for w in study.get('worlds',[])):
                raise ValueError('This test supplies evidence for a frozen study')
        archive=self.store.root/'trash'/'experiment-removals'/self.id/digest({'test':test_id,'time':now()})[:24]
        self.store.write_json(archive/'queue-before-removal.json',state)
        # The executor's shared state is mutated synchronously on its event loop.
        # Workers check membership before taking another preselected job.
        for m in runs:
            self.store.move_run_to_trash(m['id'])
        state['jobs']=[j for j in state['jobs'] if j.get('test_id')!=test_id]
        if state.get('planner_spec'):
            state['planner_spec']['tests']=[t for t in state['planner_spec']['tests'] if t['id']!=test_id]
        if not state['jobs']:
            state['status']='deleted'
        state['updated_at']=now()
        self.store.write_json(self.path,state)
        return {'batch_id':self.id,'test_id':test_id,'deleted_runs':len(runs),'status':state['status']}

    def recover(self):
        """Service restart preserves attempts, but never pretends native state can resume."""
        state = self.read()
        if state['status'] != 'running':
            return
        for job in state['jobs']:
            if job['status'] != 'running':
                continue
            for attempt in job['attempts']:
                if attempt['status'] == 'running':
                    metadata = self.store.get(attempt['run_id'])
                    if metadata['status'] not in ('completed','errored','stopped','interrupted'):
                        metadata = self.store.interrupt(attempt['run_id'], 'service_restart')
                    attempt.update(status=metadata['status'], reason=metadata.get('termination_reason'), ended_at=now(),
                                   metrics=metadata.get('metrics', {}))
                    job['status'] = ('excluded' if metadata.get('feasibility_status') == 'unverified' else
                                     'completed' if metadata['status'] in ('completed','errored') else 'pending')
        state.update(status='paused', updated_at=now())
        self.store.write_json(self.path, state)

    async def execute(self, *, max_jobs=1, technical_retries=0, allow_live=False, parallelism=1, run_factory=Run, test_id=None):
        if not 1<=max_jobs<=10000 or not 0<=technical_retries<=2 or not 1<=parallelism<=16:
            raise ValueError('Execution bounds out of range')
        if technical_retries and run_factory is Run:
            raise ValueError("Fresh-run retries are disabled; continue the original run with Resume")
        with exclusive(self.directory/'executor.lock'):
            state = self.read()
            selected=self.selected_jobs(state,test_id)
            if run_factory is Run and any(j['status']=='pending' and j['attempts'] for j in selected):
                raise ValueError("Unfinished runs already exist. Open each saved run and use Resume this run; starting fresh copies is disabled")
            study = None
            if state.get('freeze_id'):
                from backend.app.studies import Study
                study = Study(self.store,state['freeze_id'])
                study.check_sources()
            if not allow_live and any(j['config']['cognition']['provider']!='scripted' for j in selected if j['status']!='completed'):
                raise ValueError('Live-provider execution requires separate explicit authorization')
            if study:
                models={j['config']['cognition']['model'] for j in selected
                        if j['status'] not in ('completed','excluded') and j['config']['cognition']['provider']=='ollama'}
                if models:
                    await study.check_model_server(models)
            with exclusive(self.directory/'control.lock'):
                control=json.loads(self.control.read_text(encoding='utf-8')) if self.control.exists() else {}
                control.update(stop=False,stopped_tests=[t for t in control.get('stopped_tests',[]) if test_id is not None and t!=test_id])
                self.store.write_json(self.control,control)
            state['active_test_ids']=sorted({j.get('test_id') for j in selected if j.get('test_id')})
            state.update(status='running', technical_retries=technical_retries, parallelism=parallelism, updated_at=now())
            self.active_state=state
            state.pop('error', None)
            self.store.write_json(self.path, state)
            async def execute_job(job):
                # Native state cannot resume after an executor interruption.
                for attempt in job['attempts']:
                    if attempt['status']=='running':
                        attempt.update(status='interrupted', reason='executor_restart')
                        metadata = self.store.interrupt(attempt['run_id'], 'executor_restart')
                        attempt.update(ended_at=now(), metrics=metadata.get('metrics', {}))
                failures = 0
                while True:
                    cfg = EpisodeConfig.model_validate(job['config'])
                    frozen_world = study.bind(cfg.model_dump(),state['split']) if study else None
                    ownership = {'batch_id': self.id, 'job_id': job['job_id'],
                                 'pair_key': job['pair_key'], 'replicate': job.get('replicate',0)}
                    for key in ('test_id','test_name','organization_id','organization_name'):
                        if key in job:
                            ownership[key] = job[key]
                    if isinstance(run_factory, type) and issubclass(run_factory, Run):
                        run = run_factory(cfg, self.store, ownership=ownership)
                    else:
                        run = run_factory(cfg, self.store)
                    attempt = {'id':digest({'batch':self.id,'job':job['job_id'],'index':len(job['attempts'])+1})[:32],
                               'run_id':run.id,'status':'running','created_at':now()}
                    job['attempts'].append(attempt)
                    job['status']='running'
                    run.meta.update(batch_id=self.id, job_id=job['job_id'], attempt_id=attempt['id'],
                                    pair_key=job['pair_key'], replicate=job.get('replicate',0))
                    run.meta.update(ownership)
                    if isinstance(run, Run):
                        self.store.update(run.meta)
                    self.store.write_json(self.path, state)
                    try:
                        await run.initialize()
                        if frozen_world:
                            native_world = json.loads((run.directory/'world.json').read_text(encoding='utf-8'))
                            if digest(native_world)!=frozen_world['technical_world_hash']:
                                raise ValueError('Actual materialized native world differs from freeze')
                            run.meta.update(freeze_id=study.id,split=state['split'],
                                freeze_purpose=study.read()['payload']['purpose'],causal_world_hash=frozen_world['causal_world_hash'])
                            self.store.write_json(run.directory/'freeze-binding.json', {'freeze_id':study.id,
                                'split':state['split'],'technical_world_hash':digest(native_world),
                                'causal_world_hash':frozen_world['causal_world_hash']})
                        run.meta.update(batch_id=self.id, job_id=job['job_id'], attempt_id=attempt['id'],
                                        pair_key=job['pair_key'],replicate=job.get('replicate',0),status='running')
                        if isinstance(run, Run):
                            self.store.update(run.meta)
                        while run.meta['status'] not in ('completed','errored','stopped','interrupted'):
                            if self.stopping(job.get('test_id')):
                                await run.stop()
                                break
                            await run.advance()
                    except Exception as exc:
                        attempt['error']=str(exc)
                        if run.meta['status'] not in ('completed','errored','stopped','interrupted'):
                            run.meta.update(status='errored',termination_reason='batch_execution_error',error=str(exc))
                            if isinstance(run, Run):
                                from backend.app.evaluation import metrics
                                if run.frames:
                                    run.meta['metrics'] = metrics(run.frames, run.cognition.summary(),
                                        run.config.schedule.max_ticks, 'batch_execution_error')
                                self.store.update(run.meta)
                    finally:
                        await run.stop()
                    reason = run.meta.get('termination_reason')
                    excluded = run.meta.get('feasibility_status')=='unverified'
                    stopped = run.meta['status'] in ('stopped','interrupted')
                    technical = run.meta['status']=='errored' and not excluded
                    attempt.update(status=run.meta['status'], reason=reason, ended_at=now(),
                                   metrics=run.meta.get('metrics', {}))
                    job['status']='excluded' if excluded else 'pending' if stopped else 'completed'
                    self.store.write_json(self.path, state)
                    if stopped or excluded or not technical or failures>=technical_retries:
                        break
                    failures += 1
                    job['status']='pending'
            pending = iter([j for j in selected if j['status'] not in ('completed','excluded')][:max_jobs])

            async def worker():
                while not self.stopping():
                    job = next(pending, None)
                    if job is None:
                        return
                    if self.stopping(job.get('test_id')) or not any(j['job_id']==job['job_id'] for j in state['jobs']):
                        continue
                    await execute_job(job)

            try:
                # Workers share state on one event loop; writes contain no awaits.
                outcomes = await asyncio.gather(*(worker() for _ in range(parallelism)), return_exceptions=True)
                errors = [str(o) for o in outcomes if isinstance(o, BaseException)]
                if errors:
                    state['error'] = '; '.join(errors)
            except asyncio.CancelledError:
                self.request_stop()
                state.update(status='paused', updated_at=now())
                self.store.write_json(self.path, state)
                self.active_state=None
                raise
            state.update(status='deleted' if not state['jobs'] else 'completed' if all(j['status'] in ('completed','excluded') for j in state['jobs']) else 'paused', updated_at=now(),active_test_ids=[])
            self.store.write_json(self.path, state)
            self.active_state=None
            return state
