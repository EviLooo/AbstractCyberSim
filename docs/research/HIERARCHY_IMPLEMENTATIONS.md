# Choosing and comparing hierarchy implementations

Choose **One coordinator leads the team → Hierarchy implementation** in New
environment or in each experiment team. The same choices are in advanced settings.

| Option | Delegation and completion | Resume |
|---|---|---|
| Original · exact actions | Coordinator selects each action; workers follow or wait | Supported |
| Ours · verified goals | Typed observable goals; workers choose actions; local completion checks | Supported |
| Yazeed / PR #4 · flexible goals | Model-defined goals and criteria; explicit revisions and cancellation; completion is a worker claim for coordinator review | Supported in this adaptation |

The PR option is adapted from https://github.com/EviLooo/AbstractCyberSim/pull/4,
head `754ba77c52ac29a77d38e99eb53f3b5f1bd6f89c`. It is not a wholesale merge and
does not install PR #3. Original contracts and organization logic are in
`packages/contracts/delegation.py` and `backend/app/pr4_hierarchy.py`. The original
provider subclass was omitted: provider transport, tokens, context retrieval,
parallelism and structured-output correction all use the current shared Cognition.
The original role prompts are retained as separate files. Source metadata identifies
the upstream PR/head and the local adaptation version in every new PR-mode run.

## Module boundaries

`backend/app/hierarchy_registry.py` constructs the controller selected by TeamConfig.
Our controller remains in objectives.py. pr4_adapter.py implements the same runtime
operations by composing the PR's GoalOrganization, without replacing Run or duplicating
the API adapter. These operations cover leader input/review, issue, worker context,
candidate scope, action admission, post-action reports and serialized lifecycle.

All implementations share the existing native engine, simulated message bus, private
worker observations, team budgets, worker concurrency, storage, replay, deletion and
authenticated checkpoints. Swarm and Independent do not activate hierarchy controllers.
Historical configurations without a mode retain the original action implementation.

PR mode preserves free-text goals and completion criteria, source-controller bounds,
subnet target scopes, worker-bound identity/revision checks, delivered cancellation,
stale-command handling and review based on delivered reports. It does not apply our
fixed-goal completion predicate. A completed progress report becomes
`completion_claimed`; it pauses further decisions until leader review and never sets
native mission success. A new revision or cancellation still incurs message delay.
Already admitted native actions continue; cancellation does not undo their effects.

Our local task-step cap is not imposed on the PR mode: the upstream objective has
an expiry clock (at most 50 ticks) and shared mission/action/token limits. These and
the stricter source scopes are implementation differences, not hidden equalizations.
Peer native evidence accepted by the verified-delivery path remains usable under the
PR's evidence gate. Sharing evidence still never transfers owned sessions or caches.

## Host-platform adaptations

- The original PR explicitly blocked V2 checkpoint restore. This adaptation stores
  objective ownership, revisions, pending cancellations, worker claims, review
  signatures, progress, diagnostic baseline state and error latches in the existing
  service checkpoint alongside native/RNG state. No upstream restore prohibition
  is copied into Run. Scripted and mocked-API restore checks qualify this software
  path; they do not establish scientific model performance.
- Invalid structured decisions get the same bounded correction and usage accounting.
  Persistently invalid worker output executes no replacement native action and blocks
  that revision pending leader review. Invalid coordinator output retains existing
  goals. Budget, context, refusal and transport failures keep their existing handling.
- The original PR had no functioning programmed objective planner. Programmed mode
  here uses an explicitly diagnostic adaptation of the current report-based planner
  and local worker ranking. Its generated criteria are evaluated only to produce
  scripted completion claims; no hidden world truth is used. This baseline was not
  qualified by the PR author and is not identical to an autonomous model strategy.
- The original PR restricted V2 to exploration. This adapter can use the common
  experiment planner and per-world native feasibility check. Existing freeze and
  scientific-comparison requirements remain; running a planner batch does not
  constitute scientific qualification. Metadata records that qualification is not
  established. Manual exploration remains marked as intervention by the host.
- Additional same-platform report citation retention and protocol-error metrics are
  shared with our objective mode. The upstream report envelope gates still apply.

## Set up the comparison

1. Create one test with Investigate and the environment settings you intend to freeze.
2. Configure two teams as hierarchy, with matching workers, model, reasoning, output
   limit, team budget, review interval and communication settings.
3. Select **Ours · verified goals** for one team and **Yazeed / PR #4 · flexible
   goals** for the other. Give them recognizable team labels.
4. Use a small pilot first. Repetitions use matching generated seeds and world instances
   for both organizations. Different actions can lead to different later outcomes.
5. Read experiment results by team/implementation: mission success, ticks and tokens.
   Completion claims are separate from verified delegated-goal completion. Count
   protocol errors and interruptions separately and declare trial handling up front.

Comparison results, review screens, saved configurations, run labels and CSV identify
the implementation, so identically named hierarchy teams remain distinguishable.
Historical metadata labels are enriched from their saved config only; outcomes and
paid token totals are not recomputed. The existing formal frozen-study contrast is
still hierarchy versus swarm; the planner table is descriptive and does not provide
a new significance test for arbitrary hierarchy variants.

## Validation and limits

Tests use scripted native runs and intercepted/mocked model responses only. They
exercise paired worlds, all three selectable modes, progress/claims, revisions,
cancellation, target/source/evidence gates, concurrent API requests, usage accounting,
invalid-output isolation and checkpoint branching. The scripted PR diagnostic completed
Investigate, Combine and Recover fixtures. That is a software check, not a measured
real-model success rate or evidence that one hierarchy is superior.

No live model inference, paid batch, force-push or automatic GitHub merge is part
of installing these options. Full original PR behavior and limits remain documented
in its draft description; this repository tests and labels the adaptation explicitly.
