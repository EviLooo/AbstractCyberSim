# Development-only calibration pathway v1

**DEVELOPMENT ONLY — NOT A FINAL STUDY OR HELD-OUT PROTOCOL.**

This adds an explicit researcher-side `development_calibration_v1` binding to
the existing Batch/Run supervisor. It authorizes no execution by itself. It does
not create a Study, validation/test worlds, a new scenario, or an approved sample.
Authority remains [the revised plan](REVISED_GRADUATION_PLAN.md); treatment remains
[Qwen with Organizational Guidance](COGNITION_RESEARCH_NOTE_V1.md).

## Qualified scope and source compatibility

Only `dev-investigate-2`, split `development`, seed 100, two workers is supported.
World ID: `87b49658084274274d4f1aacce3f5203f477d342106fc25b95096ca565b39021`.
Technical world hash: `7712d9635c7a23f92b3ca94955cc5cf2c6c5ab2da4b7d0ebf98d440affd3223e`.

The existing one-world witness is read from the ignored private directory
`.local/development-world-qualification/5f39c27e43ab499a8f87fa2bb0173409/`.
Its checksum manifest is pinned, including original configuration, world, initial
pair, witness, metadata and supervisor receipt. It proved four legal native
actions, 7/180 ticks and 1/12 attempts, without model calls. No world is generated
or witness rerun by preview/binding creation in this implementation task.

Adding admission code changes the full service fingerprint. The witness is **not
rewritten or relabelled** with that new fingerprint. Its original fingerprint
`2db4f0392068cdcbbf506acd25fcb7e51550986704a8ee2ff0bd1b3af1c2321e` and source manifest
remain immutable. A separately recorded compatibility review permits differences
only in these six files for this admission-only implementation:

* `backend/app/development_calibration.py`
* `backend/app/batches.py`
* `backend/app/batch_supervision.py`
* `backend/app/cli.py`
* `backend/app/evaluation.py` (development eligibility exclusion only)
* `backend/app/studies.py` (reject development-world promotion only)

All native engine/scenario code, world contracts, providers, prompts, memory,
organization mechanisms, baselines and metric reducers remain byte-identical to
the witness's source manifest. The original draft resource-file hash is checked
too; there is no automatic budget increase. The new binding captures exact current
source/dependency/Python identities and both sides of each source difference.
Any subsequent source/dependency change invalidates that binding. New code in an
allowed file is not approval to execute; every job still needs explicit review
of that exact bound revision. Original final-study source gates are unchanged.

At a later authorized episode, the existing Run initialization and feasibility
gate remain active. The actual initial native world must match the saved technical
world hash before competing decisions. This is a fresh execution of the same
qualified configuration, not replacement with an easier world. Privileged witness
contents never enter the worker/coordinator prompt or private decision context.

## Four previews, individually authorized

The exact proposed order is:

1. `evidence_controller`, Hierarchy.
2. `evidence_controller`, Swarm.
3. `qwen_organizational_guidance_v1`, Hierarchy.
4. `qwen_organizational_guidance_v1`, Swarm.

These are diagnostic development episodes, not a final sample or H1/H2 test.
All share the witnessed world, role generation, starting access, native worker
count/capacity, horizon, attempts, transport and applicable cognition ceilings.
Only the declared policy/provider/model treatment and architecture differ.

Binding and queue creation are preview operations only. Binding IDs and job/queue
IDs are deterministic; original witness files are not copied into public inputs.
No attempt/run is constructed until an execution request names the **next
unattempted job** and supplies a nonempty human `authorization_reference`.
`max_jobs` must be 1 and `technical_retries` must be 0. Authorization binds job,
calibration ID, controls hash and current source manifest hash. It is an explicit
audit reference, not a password, access token or cryptographic proof of identity.

Completing or interrupting one job never authorizes the next. Resume schedules
untouched jobs only under a new explicit authorization; attempted jobs cannot be
automatically replayed. Crash-window reservations are recovered conservatively.
Changing the authorization reference cannot reset an attempted job in the same
immutable queue. Do not create a new binding/store merely to retry a failure.

Qwen jobs additionally require `allow_live=True` / `--allow-live`. Authorizing a
baseline does **not** check Ollama for future jobs or grant live permission.
Baseline cognition is explicitly scripted, not an unannounced Qwen fallback.

## Unchanged resource and execution policy

* Pinned `qwen3.5:4b`/Ollama 0.40.16 scope and model-aligned token counter.
* Temperature 0, `think:false`, context 24576, output 512, safety reservation 1024,
  no truncation or shifting, and the existing complete-input validation.
* Absolute request deadline 300s, including preparation/counting and repairs.
* Execution 880s, cleanup 10s, evidence 10s; no overall clock reset for repairs.
* 40,000 team tokens, 64 total HTTP calls, all leader/worker/repair costs included.
* Unknown usage remains reserved rather than free; role accounting is preserved.
* Native horizon 180 ticks, 12 team access attempts, `per_worker` capacity.
* Existing transport: 1,000,000 bytes/tick, 64 envelopes/tick, TTL 10, no loss/extra
  delay in this exact configuration.

The canonical native Run still executes in the existing GO-gated Windows Job
Object worker. Parent cancellation, forced termination, request caps, cleanup and
interruption receipts are unchanged. There is no new scheduler or child execution
substitute. In-process fake factories are tests only, not native qualification.
No keep-awake request or permanent system setting is activated here.

The [final-gate timing limitations](PHASE2_FINAL_GATE_V1.md) still apply:
Windows scheduling/suspension and parent disk I/O are not hard real-time; external
Ollama service computation is outside the owned Job Object. No stronger guarantee
is implied by adding development admission.

## Labeling and separation from final study

Run metadata is tagged before initialization and again by the parent on early
failure: `purpose=development_calibration`, `execution_mode=development_calibration`,
`split=development`, `development_only=true`, `eligible_for_final_study=false`, plus
calibration ID and individual authorization. Config purpose stays the existing
`evaluation` value so no public EpisodeConfig/JSON/TypeScript contract changes are
needed; **metadata** identifies developmental interpretation unambiguously.

No `freeze_id`/`freeze_purpose` is invented. `compare_research` rejects development
provenance even if somebody copies final-study labels onto the metadata. Study
creation rejects moving a calibrated development world into validation/test.
The original Study still requires three real splits, native witnesses, immutable
sources and the full proposed-study protocol. This pathway does not satisfy or
weaken that final-study admission gate.

All nine metric definitions/versions remain unchanged. The new exclusion checks
observation eligibility, not a metric formula. Native outcomes, mission failures,
technical errors, censoring, known/unknown usage and `citation_diagnostics_v1`
retain their existing meanings. No rationale is a ground-truth reasoning label.

## Preparation commands and remaining authorization

Read-only preview:

```powershell
.\.venv\Scripts\python.exe -B -m backend.app.cli calibration-preview
```

Preparing a private binding/queue (still no episode):

```powershell
.\.venv\Scripts\python.exe -B -m backend.app.cli calibration-create --data-root .local/development-calibration
```

After a separate user authorization, the existing `batch-run` accepts the prepared
batch ID, the same `--data-root`, `--execute`, `--authorize-job JOB_ID` and
`--authorization-reference REFERENCE`. Use `--max-jobs 1`; add `--allow-live` only
for an individually authorized Qwen job. This document does not authorize running
that command. Store/reference/job values must come from the prepared preview.

The baseline needs the pinned local CC4 runtime and normal native resources, not
model residency or Ollama. Baseline completion/decision quality is unmeasured here.
The native privileged witness was fast (~0.36s) but does not predict live-model
mission time. Historical Hierarchy/Swarm technical qualifications consumed ~678s/
489s with early stopping and different call profiles. The 880s/40,000-token proposal
is not proven sufficient for full Qwen missions on the current CPU.

This specific world has a valid cached credential and a short single-worker path.
It is appropriate for cost/interface calibration, not proof of difficult
investigation or communication necessity. Human review must accept that scope,
review the bound resource policy/source delta, authorize one baseline episode,
inspect its outcome, then decide separately about any next job. No final sample
size, hypothesis test, held-out protocol or scientific conclusion is approved.
