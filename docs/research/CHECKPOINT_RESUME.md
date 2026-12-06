# Resuming a saved simulation

New runs save a local execution checkpoint at initialization and after every
completed tick. Open the run, select a saved step with replay, and choose Resume
from step. With no replay step selected, the button uses the latest checkpoint.
A new paused run opens. Press Run or Step to continue.

The source run and its evidence remain intact. Branch metadata records parent
run, parent tick and inherited token usage. Earlier inherited ticks resolve through
the parent chain while those source runs are available. Removing a parent run can
make its older checkpoints unavailable to descendants.

A checkpoint contains the native engine object graph, native/global random state,
private agent memories, message queues, delivery timing, organization state and
provider accounting. Restoration starts a new isolated engine process and loads
the saved execution state. Earlier actions are not replayed through a model.

Provider calls in an incomplete failing tick may be repeated. Checkpoints cover
completed tick boundaries, not individual calls within a tick. Already incurred
parent usage and unknown-usage reservations remain charged against the branch
budget. No money or tokens are refunded by branching. Future model outputs may
differ and success is not guaranteed.

Historical runs created without checkpoints remain replay-only. Terminal mission
checkpoints require selecting an earlier tick. A running source must be paused.
Run and interpreter resource limits still apply.

Checkpoint manifests authenticate both state files with HMAC and file hashes.
The key lives at artifacts/.checkpoint-key. Back up the entire artifacts directory,
including that hidden key. An exported run ZIP alone is not a portable executable
checkpoint. The API accepts a run ID and tick, not uploaded pickle data.

Execution-code compatibility and native version locks are checked. Provider and
prompt updates are allowed so formatting or provider fixes can be used after a
failure. Other state-code changes require a compatible checkpoint implementation.
Resumed branches carry lineage and are excluded from ordinary standalone
comparisons as independent repetitions.

The running workbench uses POST /api/runs/{run_id}/resume?tick=N. Tick is optional
and defaults to the source run's latest checkpoint. Resume itself makes no LLM call.

Verification uses scripted native engines and mocked provider responses only.
Checks compare restored future engine truth, observations, private views,
actions, coordinator state and messages with an uninterrupted scripted run for
all four research recipes and all three organizations. Separate checks cover
backend restart, corruption rejection, API branching and mocked OpenAI failures
with inherited usage and no replayed earlier calls. Standard CC4 and legacy
profiles were also checked with scripted state comparison.

Parallel request synchronization objects are ephemeral and excluded from saved
cognition state. Snapshots are taken only after worker tasks are joined. A reviewed
default-field migration handles the new worker_parallelism setting, with four as
the default for API workers. A resumed branch uses the current provider scheduler.
