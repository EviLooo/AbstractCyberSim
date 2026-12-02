# Phase 2 final engineering gate v1

**DRAFT — NOT APPROVED FOR HELD-OUT RUNS.** No live inference, native episode,
scientific run, world generation or freeze was performed for this gate.
This supplements [the evaluation draft](COGNITION_EVALUATION_DRAFT_V1.md), preserving
its configuration proposals and [the Phase 1 treatment](COGNITION_RESEARCH_NOTE_V1.md).
Authority remains [the revised plan](REVISED_GRADUATION_PLAN.md).

## 1. Batch supervision: implemented scope

Controlled native `Batch.execute()` now delegates **one episode at a time** to a
GO-gated child under the existing Windows Job Object watchdog. Batch remains the
only scheduler; ordinary exploratory/API runs and software-qualification queues
retain their existing path. The canonical native Run cannot be constructed in
the queue parent, and substituted Run subclasses cannot bypass this route.
Injected fake run factories remain a unit-test seam, not a qualified native path.

The parent reserves a unique run/attempt identity and persists it before launch.
The child verifies the descriptor hash/source fingerprint, then reuses the real
Run, EvaluationSession, Cognition, MessageBus, organization/native gates and frozen
world binding. Reserved IDs cannot overwrite existing evidence. No policy,
prompt, candidate, model, generation setting or research metric is changed.

Request limits still include preparation/counting and repairs. Each repair is
clamped to the same episode deadline. The independent parent watchdog cuts off
the owned job at the **880-second execution boundary**, reserving the remaining
10+10 seconds for termination/reaping and evidence. It does not give a stalled
provider an extra 300 seconds or reset the episode clock. Normal child cleanup
can finish earlier; a stalled child is terminated rather than trusted to cancel.

Windows Job Object membership precedes GO; engine and tokenizer descendants
inherit containment. Closing the job also removes descendants left by an exited
worker. Parent cancellation or Batch stop signals the watchdog without closing
user applications. No keep-awake request is enabled by this Batch path.

The parent supervisor is the classification authority. A child success written
before a watchdog timeout or suspension is **not** accepted as a clean result.
Technical/interrupted metadata and pending native actions are preserved. Scheduling
may resume untouched jobs; controlled scientific attempts are not retried.
Legacy stop/resume behavior outside the controlled scientific path is unchanged.

## 2. Accounting after a forced stop

Evaluation cognition writes an append-only reservation **before HTTP dispatch**,
using a default-no-op provider hook. It records ordinal, actor/role, reservation
and repair identity. Normal settled transcripts carry that same ordinal.

After termination, reconcile settled charges with pending reservations. Keep
known actual tokens separate from unknown reserved amounts and include coordinator
and repair costs. A pending reservation means “may have dispatched”, not proof
the server received a request. Counts with pending reservations are explicitly
conservative dispatch-attempt counts. Corrupt/missing settlement evidence reserves
the full team budget rather than treating usage as zero. This affects only new
supervised-attempt accounting, never historical scores or evidence.

Original metric formulas/versions remain unchanged: generic/mission 1.0, behavior
1.0, research_metrics_v1.1 and research_comparison_v1. Native outcomes and recorded
events still supply mission/effort/investigation/waste/coordination/recovery/
information/model-cost/mechanism values. A rationale is not a truth label.
`citation_diagnostics_v1` remains separate. Interrupted/technical runs are distinct
from ordinary mission failures and horizon censoring; comparison exclusions and
all outcome counts still require prospective human review.

## 3. Timing and containment limitations

This is **not a strict Windows real-time guarantee**. Existing watchdog polling,
kernel scheduling and the recorded three-second reaping tolerance apply. Suspended
or interrupted monitoring is classified distinctly. Job termination controls the
worker and its owned processes; ordinary filesystem/SQLite writes in the parent
are measured best-effort, not OS-preemptible. Measured parent evidence overruns are
explicit technical outcomes. A system/storage stall can prevent timely receipt
persistence; no software can promise successful disk persistence during such a
stall. Do not describe the saved receipt as a hard deadline proof in that case.

The pre-existing Ollama daemon is intentionally **outside** the job. Killing the
HTTP client ends the owned request path, but this offline gate does not prove
when the external daemon stops server-side computation. Do not claim all external
GPU/CPU inference activity is OS-contained. A separately authorized runtime check
must observe disconnect cancellation before asserting that stronger property.
The daemon is neither killed nor restarted automatically.

## 4. Paired configurations versus witnessed native worlds

`paired_world_audit.audit_pairs()` is offline-only. It checks the resolved paired
configuration contract and looks for saved witnesses with matching materialization,
source, configuration hash and world identity. It does not generate or replace a
world. Study freeze now also rejects disagreement between qualification world ID,
saved world, metadata world ID and resolved configuration hash.

The 14 draft cells have matched configuration pairs (worker counts, action capacity,
model/token/timeout settings, transport, scenarios, role-generation seeds and starting
access). This is **not** evidence that their native worlds have been witnessed.
Nine saved local world records were inspectable; none provides a qualified,
current-source matching witness for a draft cell. Short technical pilot qualification
is not the full mission-feasibility witness required for evaluation. No existing
Study freeze was found in the local artifacts directory.

| Proposed held-out cell | Offline finding | Readiness |
| --- | --- | --- |
| heldout-candidate-linear-2 | Confirmed effective duplicate of dev-linear-2: compiler forces import_enabled, while credentials/namespace/world/other settings match | Excluded: causal separation fails; missing current witness too |
| heldout-candidate-investigate-2 | Declared combination is identifiable, but no current matching witness/validated causal split | Not ready |
| heldout-candidate-combine-2 | No current matching witness/validated causal split; recipe ignores some knobs, so a numeric difference is insufficient | Not ready |
| heldout-candidate-recover-2 | No current matching witness/validated causal split; actual loss/recovery timing unqualified | Not ready |

The linear collision was confirmed from the actual compiler branch using AST,
without importing CybORG. Do not change the compiler, repair the draft silently,
substitute worlds or accept seed/IP renaming as separation. The original 84-preview
JSON remains unchanged. Both affected rows are reported; no split is frozen.
Existing Study component/role coverage and causal-hash checks remain mandatory.
Each future compared episode also verifies its actual materialized world hash
against the previously qualified frozen world **before any competing decision**.

## 5. What the local runtime evidence supports

| Saved technical qualification | Requests | Actual tokens | Recorded duration | Native ticks |
| --- | --- | --- | --- | --- |
| Independent bbc37fd3589842908f16f2dce7fa6d25 | 1 worker | 2,289 | HTTP 65.40s; child 68.30s before persistence | 2 |
| Hierarchy c4ce70b9009746bd8497fd201ae9f702 | 6 worker + 3 coordinator | 26,870 | HTTP sum about 669.22s; supervisor 677.63s | 4 |
| Swarm 3b50a7fc62294dc7817986a3aa2571a4 | 4 worker | 18,183 | HTTP sum about 463.47s; supervisor 489.17s | 2 |

These are different technical workloads, not paired scientific efficiency results.
All stop at technical criteria; no mission success was established. Larger Swarm
inputs around 6,600 tokens consumed roughly 155–168s per completed HTTP call, plus
pre-dispatch work. Earlier long-input cancellation under 180s is not evidence of
a model crash. Coordinator calls count fully, not as free control traffic.

The proposed 300s request/880s execution/10s cleanup/10s evidence/40,000-token/
64-request settings are now bounded in implementation, **not approved or proven
sufficient for meaningful full missions on this CPU**. Hierarchy used about 77%
of the proposed execution allowance for only four ticks; Swarm about 56% for two.
Busy native ticks can require no new model call, so do not extrapolate linearly
to 180 ticks or claim an exact mission-time forecast. The 64-call ceiling is a
safety ceiling, not a plausible throughput promise within 900 seconds.

## 6. Smallest defensible next development scope

After human review and separately authorized native witness preparation, start
with **dev-investigate-2 only**: the evidence-controller Hierarchy/Swarm pair, then
the same world's guided-Qwen pair if resources and supervision are authorized.
That is at most four explicitly reviewed episodes, staged, not an automatic sweep
or final study sample. Measure cost, technical error/censoring and artifact quality;
do not infer organization superiority. Valid cached credentials can simplify this
cell, so it does not establish difficult investigation or peer-evidence benefit.

Do not add four-worker sensitivity, recovery or held-out episodes yet. To inspect
the complementary communication mechanism, dev-combine-2 is a later conditional
pair after witness/resource feasibility, not part of this minimal first stage.
If full complementary missions are required immediately, prefer an already
available faster inference device capable of the **same frozen model and context**,
then requalify its runtime identity/cancellation behavior. Alternatively explicitly
restrict the CPU development goal to bounded cost/feasibility diagnostics. Do not
silently raise budgets, reduce context, change model or weaken the mission/gates.

## 7. Verification and remaining gates

Targeted tests cover mock stalls/deadlines, external cancellation, saved unknown
usage, actor/leader cost, no automatic retry, stop/resume, GO/source/descriptor
checks, paired configuration mismatch, witness identity, forced linear collision,
stable metrics and existing API contracts. Inert Python fixture trees additionally
exercise real Windows Job Objects with sleeping “engine/tokenizer” children and
an exited parent. They are not actual engine or inference processes.

Remaining blockers: no current witnessed draft worlds; invalid linear held-out
separation; meaningful causal split/component review for the other held-out slots;
human approval and CPU budget feasibility; external Ollama cancellation qualification;
final development/sample/exclusion decisions before any held-out freeze. Optional
matplotlib is absent, so the existing plot test remains excluded, not passed.
No dependency installation is performed here.

The draft is ready for **human review**, not scientific execution. Job containment
has mocked and inert-process qualification; a newly supervised real native/LLM
Batch episode has not been executed by this gate. Preserve all previous live
qualification artifacts and never present these tests as scientific outcomes.
