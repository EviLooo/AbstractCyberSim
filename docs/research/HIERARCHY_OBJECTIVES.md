# Objective-based hierarchy (organization 2.1)

The coordinator allocates bounded goals. Persistent workers choose their own
actions over multiple native ticks. This is an implemented architecture, not a
claim that hierarchy outperforms swarm or that a particular model will succeed.
Research motivation and primary sources are in DEVELOPMENT_RESEARCH_LOG.md §25.

## Select the mode

The selector is now named **Hierarchy implementation** in both the simple and
advanced editors. It offers:

- **Original · exact actions** (`action_v1`).
- **Ours · verified goals** (`objectives_v2`, organization 2.1).
- **Yazeed / PR #4 · flexible goals** (`pr4_v2`, adaptation pr4-adapted-1.0).

The remaining sections describe our verified-goal implementation. See
HIERARCHY_IMPLEMENTATIONS.md for the PR option, its source, explicit differences,
checkpoint qualification and how to set up a paired comparison.

In New environment or the experiment's team settings, choose **One coordinator
leads the team**, then **Hierarchy implementation → Ours · verified goals**.
New research-profile defaults select this mode. Old configurations
without `team.hierarchy_mode` retain `action_v1`; selecting hierarchy in the simple
editor opts into the new default. Saved configuration summaries identify the mode.

- `team.hierarchy_mode`: `objectives_v2`, `pr4_v2`, or historical `action_v1`.
- `team.coordinator_review_ticks`: maximum review interval, default 5 ticks.
  Relevant delivered findings or worker status changes can trigger earlier review.
- Same provider/model/limits are used by coordinator and workers. All provider calls
  consume the existing shared team budget; OpenAI worker concurrency is unchanged.

## What is assigned

`packages/contracts/objectives.py` is the provider-independent contract.

An Objective contains a goal, target, permitted target scope, instructions,
`max_steps` (default 12, range 1–40), `max_ticks` (default 30, range 3–120), and
up to 16 original evidence references. The runner creates the objective ID and
issuance/deadline clocks. Scope must contain the target and may include supporting
hosts or a subnet. Identifiers must be in delivered reports or the public mission.
Evidence references must have been delivered to the coordinator.

| Goal | Observable completion at the worker |
|---|---|
| assess_services | Successful service scan and an own, locally observed probe result since delivery; a timeout is a finding |
| inspect_artifacts | Successful local InspectArtifacts since objective delivery |
| investigate_host | Legacy alias for inspect_artifacts; never remote assessment |
| gain_access | Active worker-owned session on the target |
| establish_pivot | Active worker-owned controller on the target |
| privileged_access | Active worker-owned privileged session on the target |
| discover_subnet | Successful DiscoverRemoteSystems since objective delivery |

An objective to investigate a remote host can require discovering/scanning services,
probing, gaining access and then inspecting. The worker chooses the methods and
sequence. Instructions provide priorities; they cannot invent hidden completion
conditions beyond the selected goal. To include another host, the coordinator
includes it in scope. Workers request help when the required work lies outside it.

Native actions remain bounded by the configured per-worker or team-cap schedule.
An objective never grants extra actions, reachability, sessions, credentials,
privileges, scan caches or team-wide truth. Scope filtering removes only prohibited
candidate targets from worker input; their other permitted observations remain.

## Lifecycle and reports

Workers receive objectives through the existing simulated message bus. Report and
objective messages each incur its base one-tick delay plus configured impairment.
An issued goal is not available to the worker until actually delivered.

The worker returns `objective_id`, `status`, a concise progress `note`, and one
`proposal`. Active workers can take any locally valid action in scope, using
observed hostname/address aliases. The old exact-action equality gate is not used
in this mode. Completed or blocked decisions must Sleep. Completion claims require
the corresponding locally observable condition; a coordinator's claim is not proof.
The current exact requirement and remaining allowances are supplied explicitly in
objective_state. A false completion claim gets specific feedback identifying the
missing requirement. After the existing one correction, invalid worker output is
reported as an objective-level block with validation_error and no native action.
Other workers continue. An invalid coordinator output after correction retains
existing goals, records coordinator_protocol_error, and waits for the next review.
No scripted replacement strategy or fabricated success is used. Budget, transport,
refusal and context-limit failures retain their existing error handling.

The runner also recognizes local completion, expiration and action exhaustion.
Unassigned, completed, blocked, expired or exhausted workers wait for a new delivered
objective without repeated idle LLM calls. Busy native actions continue to completion
without fresh worker calls, including when a new goal arrives or the old goal expires.
Expiry prevents new decisions; it does not roll back previously admitted effects.

`max_ticks` is measured from issuance and includes message delay. `max_steps` counts
non-Sleep proposals accepted by the organization gate, even if a later native/private
check fails. Subsequent native continuation ticks do not consume extra steps.

The leader receives automatic reports of discoveries, available native actions,
owned sessions, recent outcomes and objective status. The research runner includes
original self-observed research evidence IDs even when older than the recent native
observation window, so a long-lived credential can still be legitimately forwarded.
It does not impersonate another worker's evidence origin.

The coordinator reviews meaningful changes in delivered reports or on the periodic
clock. It may retain, replace or reallocate objectives. Null/omission retains a task;
it is not cancellation. A replacement supersedes a task only on delivery. Identical
retained goals do not reset deadlines or allowances. Additional evidence on an otherwise
unchanged goal travels in an objective envelope with the same identity and clocks;
verified intel is imported without resetting worker state. No implicit retry bypasses
configured transport loss. The leader knows what it sent, not whether it was executed.

The coordinator's Python state never reads the live worker lifecycle dictionary to
decide assignments: completion/blockage becomes known through delivered reports.
Workers communicate through the coordinator. There is no new direct peer channel.

## Scripted baseline and observability

The scripted leader converts options in actually delivered, locally ranked reports
into goals and avoids allocating the same target twice where its reports indicate
an outstanding goal. Workers run the existing local scripted ranking within the
goal scope. They are not forced to execute the action that suggested the goal.
The LLM receives scoped native options and the objective, without a scripted
suggested next action. Neither implementation receives route/credential truth.

Unlike historical action assignments, this mode does not impose the old leader's
exact-access-action reservation gate. Goal allocation is the coordinator strategy;
existing simulator resource checks still apply. Swarm's existing claim mechanism
is unchanged. Disclose these organization rules when interpreting comparisons.

Replays record `objective_events`, `objective_workers`, and the coordinator's issued
objectives alongside delivered reports. The UI shows worker goals, states, deadline
and consumed action allowances. Private knowledge views show that worker's row.
Checkpoint state includes issued tasks, worker lifecycle, limits and review clocks.

Metrics/CSV include coordinator reviews and unique delegated objectives issued,
completed, blocked, expired and exhausted. Reviews include scripted decisions and
are not billed-call counts. Issued includes tasks still in transit; terminal counts
are worker-observed states. These are distinct from native mission objectives.
Existing organization/private-evidence rejection metrics remain active.

## Evaluation limits

Freeze this implementation and model settings before new paired trials. Retain
historical action-level hierarchy results separately. Scripted/native and mocked
provider checks establish software behavior, not model performance or causal
organizational superiority. No paid model calls were used to validate this change.

Checkpoint compatibility still requires a reviewed execution fingerprint. Historical
configurations remain action-level; incompatible intermediate source snapshots are
not silently converted into new-mode checkpoints.
