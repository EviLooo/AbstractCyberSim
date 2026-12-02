# Guided Qwen evaluation infrastructure and protocol draft v1

**DRAFT — NOT APPROVED FOR HELD-OUT RUNS**

This is a coverage/configuration proposal and offline software verification note,
not a source freeze, preregistration, sample-size justification, live-run
authorization or scientific result. Authority: [Revised Graduation Plan](REVISED_GRADUATION_PLAN.md)
sections 13–15 and [Phase 1 treatment note](COGNITION_RESEARCH_NOTE_V1.md).
Do not retroactively apply these controls to historical qualifications or studies.

## Questions and treatment

The primary model treatment remains **Qwen with Organizational Guidance**
(`qwen_organizational_guidance_v1`). Mechanical `eligible_candidates`, the existing
`suggested_action`, prompts, citations, organization rules and native gates are
unchanged. No no-suggestion ablation is implemented here.

The proposed primary contrast is Hierarchy minus Swarm with two native workers,
paired within the same resolved world and resources. Examine complementary
capabilities/investigation and recovery; use linear control to diagnose overhead
and simple-task behavior. Four-worker combine/recover cells are an explicit
development sensitivity, not another uncontrolled full factorial. Compare the
competent programmed `evidence_controller` and `observed_planner` under both
organizations as diagnostic baselines; they are separate policy treatments and
have no fictitious model usage. The concrete mechanisms are compared, not every
possible hierarchy or swarm. Independent technical qualification is not a
scientific observation in this matrix.

## Existing implementation and the minimum extension

| Component | Existing enforcement | Phase 2 change |
| --- | --- | --- |
| `ExperimentSpec` / `evaluation.expand` | Validated dimensions, bounded job expansion, deterministic configurations/IDs | Reused once per explicit coverage cell; no parallel scheduler. |
| `Batch` | Saved sequential queue, process lock, live authorization, scheduling resume, optional technical retries | Opt-in `evaluation_controls_v1`, hash-bound queue identity, equal-pair validation, review gate, no automatic scientific retries or replay of interrupted attempted jobs. |
| `Study` | Qualified materialized worlds, immutable source/configuration/model binding, causal split checks, protocol prerequisites | New proposed-study execution requires shared controls; live controls must exactly match those frozen in `protocol.evaluation_controls`. Pinned Qwen server tag and installed augmented manifest hashes are distinguished. |
| `Cognition` | Same worker/leader path, bounded one-format repair, shared team token reservation, known/unknown usage, context checks | Reused by a thin evaluation-only subclass; common absolute request deadline and pre-dispatch HTTP-call ceiling include repairs and coordinator calls. |
| `Run` / engine | Worker scheduling, private observations, MessageBus, organization/native admission, ticks, team access-attempt resources, native outcomes | Unmodified. Evaluation proceeds to normal termination, not first-action qualification. |
| Metrics | Versioned event/native reducers and failure-aware pairing | Unmodified; no new scientific score from rationale or citation text. |

General exploratory/UI cognition defaults, technical pilot deadlines and existing
software-qualification queues retain their behavior. A **new frozen proposed
study** cannot execute using the unbounded legacy queue path. Existing historical
artifacts are not rewritten. No public EpisodeConfig/ExperimentSpec schema changes
were needed; the new controls are a separate researcher-side queue/protocol model.

## Proposed common resource contract — requires human review

The concrete preview is `configs/cognition-evaluation-draft-v1.json`.
`review_reference` is null, so it cannot execute through the controlled queue.
All values below are **proposals**, not approved scientific defaults.

| Setting | Draft value / source | Interpretation |
| --- | --- | --- |
| Model | Pinned `qwen3.5:4b`, Ollama 0.40.16 | Existing model-aligned counter checks runtime, tokenizer/GGUF/renderer/libllama identity before dispatch. The freeze binds installed manifest/weights; requested tag alone is insufficient. |
| Generation | Temperature 0, `think:false`, output 512 | Existing qualified generation policy; shared by worker and coordinator. |
| Context | `num_ctx=24576`, `truncate:false`, `shift:false`; safety reservation 1024 | Existing validated complete-input counter; no compression or evidence removal. Different roles may use different actual input sizes. |
| Team tokens | 40,000 | Existing research preset budget; all worker/coordinator/repair usage charged, unknown outcomes conservatively reserved. Not a per-worker allowance. |
| Absolute request deadline | 300 seconds | Candidate carried from the corrected local Swarm request policy, now identical for both architectures. Includes preparation/token counting; httpx inactivity timeout uses the same value. Requires development cost review, not silently inherited as a scientific default. |
| Episode execution | 880 seconds | Includes constructor/initialization, native witness checks and all decision ticks. Candidate local cost ceiling, not demonstrated enough for full-horizon scientific episodes. |
| Cleanup / evidence reserves | 10 / 10 seconds | Best-effort 900-second total timeline. Cleanup cannot reset the episode deadline. |
| HTTP calls | 64 including repairs and coordinator | Explicit additional safety ceiling, not the pilot's 12 calls. This is not a requested call count or evidence that 64 calls fit the token/time budgets. Requires approval. |
| Native ticks / access attempts | 180 / 12 team access attempts | Existing research presets. No extra action budget for the leader. Under per-worker capacity, at most workers × horizon native worker admission opportunities; multi-tick busy actions do not become new admissions. There is no new independent all-action quota. |
| Capacity / transport | `per_worker`; same worker count within pair; 1,000,000 bytes/tick, 64 envelopes/tick, TTL 10, no loss/delay in this coverage draft | Preserves preset settings and starting access. Peer graph vs coordinator graph is the organizational treatment; recipient-copy cost is measured. |

The 900-second cost ceiling may censor many full missions on the current CPU.
That is a **resource-feasibility blocker**, not evidence of poor organization.
Review the time/token/request trade-off using separately authorized development
work before freezing scientific settings; changing a reviewed policy creates new
queue/control identities and requires a new matching freeze. Do not increase
limits after seeing a held-out outcome. No test in this task estimates live speed.

`EvaluationControls.verify_jobs()` checks complete resolved configuration equality
within each Hierarchy/Swarm pair except name and architecture, including native
worker count, seeds/role-generation settings, starting access, scenario, horizon,
attempts, scheduler capacity, transport and all cognition settings. Both sides
must match the shared cognition contract. Baselines differ explicitly only in
provider/policy/model; their applicable ceilings remain equal. Leader costs count
inside Hierarchy's total, not an additional budget.

## Deadline, cancellation and failure policy

One monotonic start establishes an absolute execution deadline; each provider
request, including repair, is clamped to that deadline. A new request never resets
the episode clock. Counting and preparation are inside the request timeout, while
native protocol calls keep their existing independent bridge limits.

Normal completion, mission/horizon/attempt/token/request-budget outcomes remain
recorded policy outcomes. Provider/runtime errors, episode deadline expiry,
external cancellation, cleanup failure and evidence overruns are technical or
interrupted outcomes. They are retained separately, not retried automatically,
turned into native FALSE outcomes, or selected away until a success occurs.
`compare_research` already excludes technical/interrupted/unknown-usage outcomes;
report all their counts alongside any eligible estimate and review exclusions
before freeze, especially architecture-dependent resource censoring.

On cancellation, clean up only the run's owned engine; on cleanup failure attempt
kill/reap of that process and report whether reap was confirmed. The existing
MessageBus, proposal validation and engine ownership checks are not bypassed.
No hidden scripted substitution is introduced.

These are **cooperative best-effort** deadlines, not a Windows hard real-time
guarantee. Synchronous serialization, filesystem/database writes and OS suspension
are not preemptible by asyncio. A saved receipt labels its elapsed measurement
as before receipt write and detects a measured evidence overrun. A process that
suppresses cancellation or a stalled OS can exceed these bounds. Before live
scientific execution, qualify an external supervisor for this Batch invocation
(reuse existing watchdog containment where appropriate), and its interruption,
power-state and full receipt-persistence behavior. This phase does not add a
second scheduler or claim that the pilot-only Job Object watchdog now supervises
Batch automatically. Caller/supervisor cancellation takes precedence and is
covered with mocked runs. No permanent power setting changes are made.

## Explicit coverage matrix — not a final sample

| Coverage cells | Workers | Proposed split slots | Treatment pairs |
| --- | --- | --- | --- |
| Linear, investigate, combine, recover | 2 | One candidate combination each in development, validation, test | Guided Qwen, evidence controller, observed planner; each Hierarchy vs Swarm |
| Combine and recover sensitivity | 4 | Development only | Same three explicit pairs |

This creates **14 coverage cells / 84 configuration previews**, including 28 live
Qwen configuration previews; **zero episodes are executed**. It is one replicate
per listed coverage slot for software planning, not a selected scientific sample
size. No inferential power or statistical independence is asserted. The live
token ceiling of this entire draft would be 1,120,000 tokens; that is a ceiling,
not a forecast or authorization to run the list.

The draft uses seed 100 throughout and explicit condition/credential/recipe seed
combinations. Proposed development uses import-enabled/valid credentials,
validation import-disabled/invalid credentials with another recipe namespace,
and test candidates the held-back import-disabled/valid combination. These are
**split candidates, not verified causal holdouts**: a recipe may ignore a knob or
produce the same causal placement. Source generation, meaningful role coverage,
recovery timing and causal distinctness must be verified before approval.
Neither new IPs nor different numeric seeds alone establish a holdout.

The builder rejects exactly identical materialization configurations across
splits. The existing `Study.create` must later check **actual** native-witness
worlds, conservative causal hashes, split leakage and known-rule/placement
coverage. If it rejects a proposed slot, stop and redesign it through review;
do not weaken the freeze checks. This task deliberately does not materialize,
witness, freeze or certify any held-out world. Recovery presets may change before
access rather than demonstrate recovery; observable disruption must be reviewed.

Pair/job IDs are deterministic over resolved configurations, explicit treatment,
cell/split and proposed controls. Actual attempt IDs also bind the batch and
attempt index; original run IDs remain unique. Resource policy is incorporated
into run condition identity, preventing differently bounded runs from being
treated as one comparison condition. Repeated renamed worlds remain clusters,
not independent samples, under the existing comparison reducer.

## All nine dimensions and versioning

No formula or version changes: generic/mission metrics `1.0`, behavior diagnostics
`1.0`, research metrics `research_metrics_v1.1`, research comparison
`research_comparison_v1`. Definitions/limitations remain those in Phase 1.

1. **Mission Success:** native qualifying sessions/hold, not a successful first action.
2. **Completion Effort:** recorded ticks/access attempts, declared horizon and censoring.
3. **Investigation Effort:** completed probes/inspections, not claimed understanding.
4. **Wasted Attempts:** unchanged repeated access signature/epoch/newly cited typed-evidence proxy; not full relevance or rationality.
5. **Coordination Cost:** recorded recipient copies/bytes/assignments/claims/waits/duplicates; not causal benefit.
6. **Recovery:** observable loss/change to valid renewed progress/access; censored when unavailable.
7. **Information Quality:** age/conflict/refresh/stale-use proxies; not truth correctness.
8. **Model Cost:** worker/leader/repair actual usage plus labelled unknown reservations and latency.
9. **Mechanism Behavior:** recorded source/method changes and communication/native traces; rationale alone proves no mechanism.

`citation_diagnostics_v1` remains a separate offline output. Existing
`peer_evidence_uses` still covers cited typed probe/artifact records rather than
every visible address reference. Do not migrate old scores or reinterpret a
technical qualification receipt as mission success. Saved-native-fixture tests
verify rationale changes cannot change the metrics.

## Offline use and next approval gates

Preview only (no model, engine, storage queue or freeze is started):

```powershell
.\.venv\Scripts\python.exe -B -m backend.app.cli evaluation-preview configs/cognition-evaluation-draft-v1.json
```

After separate human approval and native world qualification, create a new
reviewed controls JSON containing the full controls and a nonempty
`review_reference`; include exactly that object in the new proposed-study
`protocol.evaluation_controls`. A human review reference is a recorded declaration,
not a credential or automatic proof of approval. Existing freeze protocol fields
still require the endpoint, contrasts, exclusions, retry rule, sample rationale
and authorized development-pilot reference.

The existing `batch-create` accepts the draft plus `--split`, `--freeze` and
`--evaluation-controls` for later reviewed creation, or an ordinary ExperimentSpec
with explicit controls. Controlled execution still requires the existing explicit
live authorization, matching immutable sources/model identity and a proposed-study
freeze; null review or changed queue contents fail before constructing a run.
Do not run these execution steps as part of Phase 2.

Remaining gates: supervisor/team review of treatment and exclusions; annotation
calibration of citation diagnostics; meaningful witnessed splits; budget/time
feasibility; qualified Batch-level external containment/interruption handling;
development pilot authorization; final paired sample-size/analysis justification;
new reviewed immutable freeze before any held-out use. Existing tooling does not
constitute completion of these scientific tasks.

## Verification boundaries

Unit/mocked tests cover equal resources, rejected mismatches, deterministic IDs,
worker/leader/repair/unknown accounting, absolute preparation/HTTP deadlines,
episode/caller cancellation precedence, owned-engine cleanup, no scientific
retries, no silent fallback, review/freeze binding, original metrics and pinned
manifest/server identity. Existing organization/private-evidence tests remain
responsible for unchanged access gates.

Tests use fake providers/engines and saved evidence only. Native tests, actual
tokenizer runtime checks, live inference and scientific episodes are excluded.
The existing plot test requires optional `matplotlib`; when unavailable, report
that environment limitation separately rather than claim it passed or install
it implicitly. Phase 1 files and all historical evidence remain unchanged.
