"""Opt-in evaluation bounds for the existing Batch/Run path, not agent policy.

All scientific resource choices are explicit, versioned and review-bound. These
cooperative deadlines do not promise OS containment or operation across suspend.
"""
import asyncio
import copy
import json
import time

from pydantic import Field, model_validator

from backend.app.providers import BudgetExceeded, Cognition
from backend.app.storage import digest
from backend.app.token_counting import MODEL, MODEL_DIGEST, VERSION as COUNTER_VERSION
from packages.contracts.models import CognitionConfig, EpisodeConfig, StrictModel

VERSION = 'evaluation_controls_v1'


class EvaluationControls(StrictModel):
    version: str = Field(default=VERSION, pattern='^evaluation_controls_v1$')
    cognition: CognitionConfig
    execution_seconds: float = Field(gt=0, le=86400, allow_inf_nan=False)
    cleanup_seconds: float = Field(gt=0, le=60, allow_inf_nan=False)
    evidence_seconds: float = Field(gt=0, le=60, allow_inf_nan=False)
    max_provider_requests: int = Field(ge=1, le=10000)
    review_reference: str | None = Field(default=None, min_length=1, max_length=300)

    @model_validator(mode='after')
    def counted_model(self):
        if (self.cognition.provider != 'ollama' or self.cognition.model != MODEL
                or self.cognition.ollama_num_ctx is None):
            raise ValueError('Controlled evaluations require the pinned counted Qwen/Ollama configuration')
        return self

    def verify_jobs(self, jobs):
        """Reject unequal pairs before constructing any Run or contacting a server."""
        groups = {}
        for job in jobs:
            cfg = EpisodeConfig.model_validate(job['config']).model_dump()
            if cfg['purpose'] != 'evaluation' or cfg['scenario']['profile'] != 'enterprise_cc4_research':
                raise ValueError('Controlled evaluation requires research evaluation episodes')
            if cfg['team']['architecture'] not in ('hierarchy', 'swarm'):
                raise ValueError('Controlled primary comparison requires Hierarchy/Swarm pairs')
            actual, expected = copy.deepcopy(cfg['cognition']), self.cognition.model_dump()
            if actual['provider'] == 'scripted':
                if actual['scripted_policy'] not in ('evidence_controller', 'observed_planner') or actual['model']:
                    raise ValueError('Use an explicitly identified competent programmed baseline')
                for key in ('provider', 'scripted_policy', 'model'):
                    actual.pop(key); expected.pop(key)
            if actual != expected:
                raise ValueError('Model/generation/context/timeout/team settings differ from shared controls')
            normalized = copy.deepcopy(cfg)
            normalized.pop('name')
            normalized['team'].pop('architecture')
            group = groups.setdefault(job['pair_key'], [])
            group.append((cfg['team']['architecture'], normalized))
        if not groups or any(len(g) != 2 or {a for a, _ in g} != {'hierarchy', 'swarm'}
                             or g[0][1] != g[1][1] for g in groups.values()):
            raise ValueError('Each pair must contain exactly matched Hierarchy/Swarm worlds and resource ceilings')


class ProviderRequestLimit(BudgetExceeded):
    pass


class RequestDeadlineExceeded(TimeoutError):
    pass


class EpisodeDeadlineExceeded(TimeoutError):
    pass


class EvaluationCognition(Cognition):
    """Reuse provider rendering, token counter, validation, repair and accounting."""
    def __init__(self, config, path, controls, execution_deadline):
        super().__init__(config, path)
        self.controls, self.execution_deadline = controls, execution_deadline
        self.limit_reached = False
        self.timeout_reason = None

    def before_dispatch(self, record):
        # Written before HTTP so a killed process cannot erase pending cost.
        record['evaluation_request_sequence'] = self.calls + 1
        entry = {'sequence':self.calls + 1, 'actor':record['actor'], 'role':record['role'],
                 'reserved_tokens':record['reserved_tokens'],
                 'format_repair':'format_repair' in record['input'],
                 'dispatch_status':'reserved_may_dispatch'}
        with (self.path.parent/'evaluation-provider-journal.jsonl').open('a',encoding='utf-8') as handle:
            handle.write(json.dumps(entry)+'\n')
            handle.flush()

    async def complete(self, role, actor, view, schema, fallback):
        if self.config.provider == 'ollama' and self.calls >= self.controls.max_provider_requests:
            self.limit_reached = True
            raise ProviderRequestLimit('Shared evaluation request cap reached before dispatch, including repair')
        deadline = min(time.monotonic() + self.config.timeout_seconds, self.execution_deadline)
        if time.monotonic() >= deadline:
            self.timeout_reason = 'episode_execution_deadline'
            raise EpisodeDeadlineExceeded(self.timeout_reason)
        guard = asyncio.timeout_at(deadline)
        try:
            async with guard:
                # This includes serialization, native token counting and HTTP.
                result = await super().complete(role, actor, view, schema, fallback)
            if guard.expired():
                raise TimeoutError('Provider suppressed deadline cancellation')
            return result
        except TimeoutError:
            if not guard.expired():
                raise
            self.timeout_reason = ('episode_execution_deadline' if deadline == self.execution_deadline
                                   else 'provider_request_deadline')
            raise RequestDeadlineExceeded(self.timeout_reason) from None


class EvaluationSession:
    """One absolute timeline: init/execution, then cleanup, then receipt.

    Run.advance() still owns decision/admission/metrics. Only this evaluation's
    owned engine can be killed on cleanup failure. No user process is targeted.
    """
    def __init__(self, run, controls, started):
        self.run, self.controls, self.started = run, controls, started
        self.execution_deadline = started + controls.execution_seconds
        self.cleanup_deadline = self.execution_deadline + controls.cleanup_seconds
        self.receipt_deadline = self.cleanup_deadline + controls.evidence_seconds
        self.reason = None
        self.cleanup_status = 'not_started'
        run.cognition = EvaluationCognition(run.config.cognition,
            run.directory/'provider-transcripts.jsonl', controls, self.execution_deadline)
        run.meta['evaluation_controls_hash'] = digest(controls.model_dump())
        # Bind common timing controls into comparison identity, not old metrics.
        run.meta['condition_hash'] = digest({'episode_condition': run.meta.get('condition_hash'),
                                            'evaluation_controls': controls.model_dump()})

    async def call(self, operation):
        guard = asyncio.timeout_at(self.execution_deadline)
        try:
            async with guard:
                result = await operation()
            if guard.expired():
                raise TimeoutError('Execution suppressed deadline cancellation')
            return result
        except TimeoutError:
            if not guard.expired():
                raise
            self.reason = 'episode_execution_deadline'
            raise EpisodeDeadlineExceeded(self.reason) from None
        except asyncio.CancelledError:
            self.reason = 'supervisor_or_caller_cancelled'
            raise

    async def close(self):
        try:
            async with asyncio.timeout_at(min(time.monotonic() + self.controls.cleanup_seconds,
                                              self.cleanup_deadline)):
                await self.run.stop()
            self.cleanup_status = 'closed'
        except (Exception, asyncio.CancelledError) as exc:
            self.cleanup_status = 'cleanup_failed:' + type(exc).__name__
            if isinstance(exc, asyncio.CancelledError):
                self.reason = self.reason or 'supervisor_or_caller_cancelled'
            engine = getattr(self.run, 'engine', None)
            process = getattr(engine, 'process', None)
            if process is not None:
                try:
                    if process.returncode is None:
                        process.kill()
                    async with asyncio.timeout_at(self.receipt_deadline):
                        await process.wait()
                    self.cleanup_status = 'owned_engine_killed_and_reaped'
                    engine.process = None
                    if hasattr(engine, 'log'):
                        engine.log.close()
                except (Exception, asyncio.CancelledError) as kill_error:
                    self.cleanup_status += ':unconfirmed_reap:' + type(kill_error).__name__
            self.reason = self.reason or 'cleanup_failure'
        cognition = self.run.cognition
        self.reason = self.reason or cognition.timeout_reason
        if self.reason:
            self.run.meta.update(status='interrupted' if 'cancelled' in self.reason else 'errored',
                                 termination_reason=self.reason)
        elif cognition.limit_reached:
            self.run.meta['termination_reason'] = 'provider_request_limit'
        # Preserve formula versions; recompute terminal accounting on saved frames.
        if getattr(self.run, 'frames', []):
            from backend.app.evaluation import metrics
            self.run.meta['metrics'] = metrics(self.run.frames, cognition.summary(),
                self.run.config.schedule.max_ticks, self.run.meta.get('termination_reason'))
        reason = self.run.meta.get('termination_reason')
        technical = self.run.meta['status'] in ('errored', 'interrupted') or self.reason is not None
        receipt = {'version': VERSION, 'controls': self.controls.model_dump(),
            'controls_hash': digest(self.controls.model_dump()),
            'model_identity': MODEL_DIGEST if cognition.config.provider == 'ollama' else None,
            'counter_version': COUNTER_VERSION if cognition.config.provider == 'ollama' else None,
            'reason': reason, 'outcome_class': 'technical_or_interrupted' if technical else 'recorded_policy_outcome',
            'cleanup': self.cleanup_status, 'usage': cognition.summary(),
            'elapsed_seconds': time.monotonic() - self.started,
            'execution_seconds': self.controls.execution_seconds,
            'total_budget_seconds': self.receipt_deadline - self.started,
            'deadline_kind': 'cooperative_best_effort_not_OS_enforced',
            'elapsed_measurement_boundary': 'before_receipt_write',
            'scientific_retry': False}
        # Synchronous local persistence is measured, not claimed to be preemptible.
        self.run.store.write_json(self.run.directory/'evaluation-controls.json', receipt)
        if time.monotonic() > self.receipt_deadline:
            self.run.meta.update(status='errored', termination_reason='evidence_deadline_overrun')
            receipt.update(reason='evidence_deadline_overrun', outcome_class='technical_or_interrupted')
            self.run.store.write_json(self.run.directory/'evaluation-controls.json', receipt)
        self.run.meta['evaluation_receipt'] = receipt


def draft_matrix(document, root):
    """Materialize only an explicit coverage list; no world/engine/provider starts."""
    import json
    from backend.app.evaluation import expand
    from backend.app.studies import world_configuration
    from packages.contracts.models import ExperimentSpec
    if document.get('status') != 'DRAFT — NOT APPROVED FOR HELD-OUT RUNS':
        raise ValueError('This builder accepts only an identifiable unapproved draft')
    controls = EvaluationControls.model_validate(document['controls'])
    if controls.review_reference is not None:
        raise ValueError('Draft construction cannot assert human approval')
    if not 1 <= len(document['cells']) <= 33:
        raise ValueError('Coverage is limited to 1–33 explicit cells before expansion')
    jobs, seen, split_worlds = [], set(), {}
    for cell in document['cells']:
        if cell['id'] in seen or cell['split'] not in ('development', 'validation', 'test'):
            raise ValueError('Cells require unique IDs and explicit splits')
        seen.add(cell['id'])
        preset = {'linear_control': 'investigate', 'investigate': 'investigate',
                  'combine': 'combine', 'recover': 'recover'}[cell['recipe']]
        base = json.loads((root/'configs'/('research-' + preset + '.json')).read_text(encoding='utf-8-sig'))
        base['scenario']['research'].update(cell['research'], recipe=cell['recipe'])
        base['scenario']['world_seed'] = cell['world_seed']
        base['cognition'] = controls.cognition.model_dump()
        for treatment in ('qwen_organizational_guidance_v1', 'evidence_controller', 'observed_planner'):
            cfg = copy.deepcopy(base)
            if treatment != 'qwen_organizational_guidance_v1':
                cfg['cognition'].update(provider='scripted', scripted_policy=treatment, model='')
            plan = expand(ExperimentSpec.model_validate({'name':document['name'], 'base':cfg,
                'architectures':['hierarchy','swarm'], 'worker_counts':[cell['workers']],
                'world_seeds':[cell['world_seed']], 'delays':[cell.get('delay', 0)], 'replicates':1}))
            for job in plan['jobs']:
                config = job['config']
                key = digest(world_configuration(config))
                if key in split_worlds and split_worlds[key] != cell['split']:
                    raise ValueError('The same materialized configuration crosses splits')
                split_worlds[key] = cell['split']
                paired = copy.deepcopy(config); paired.pop('name'); paired['team'].pop('architecture')
                job.update(split=cell['split'], cell_id=cell['id'], treatment_id=treatment,
                    pair_key=digest({'config':paired, 'controls':controls.model_dump(), 'split':cell['split']}))
                job['job_id'] = digest({'config':config, 'controls':controls.model_dump(),
                                       'split':cell['split'], 'cell':cell['id'], 'treatment':treatment})[:24]
                jobs.append(job)
    if not jobs or len(jobs) > 200:
        raise ValueError('Draft coverage must contain 1–200 explicit jobs')
    if len({j['job_id'] for j in jobs}) != len(jobs):
        raise ValueError('Duplicate draft job identities')
    controls.verify_jobs(jobs)
    return {'name': document['name'], 'status': document['status'], 'jobs':jobs,
        'evaluation_controls':controls.model_dump(), 'job_count':len(jobs),
        'world_status':'unmaterialized_split_candidates_require_native_witness_and_causal_leakage_checks',
        'sample_size_status':'coverage_scaffold_not_a_final_study_sample',
        'max_live_tokens':sum(controls.cognition.max_team_tokens for j in jobs
                             if j['config']['cognition']['provider'] == 'ollama')}
