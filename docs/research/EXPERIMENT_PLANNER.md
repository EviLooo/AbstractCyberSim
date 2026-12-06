# Experiment planner

The planner builds multiple named tests, runs each organization against the same
randomized trial conditions, and shows descriptive comparison results. The default
test compares hierarchy and swarm with 50 trials each. Independent teams and
additional variants can be added. No simulator or model is started by opening,
validating, importing, or saving a plan.

Each test contains the existing `EpisodeConfig`, including its scenario, mission,
resources, and step limit. The Laboratory and planner share `SimpleSetup` and
`EpisodeSettings`; simulation creation uses the existing `Run` and engine adapters.
Organization variants use the existing team, cognition, communication, and tool
capacity settings. Switching scenario profiles resets variants to compatible
profile defaults. Further compatibility checks use `EpisodeConfig` validation.

The repetitions field means trials **per organization**. A test with two
organizations and 50 repetitions creates 100 episodes. A seeded generator samples
distinct 32-bit trial seeds. Each organization in a trial receives the same world,
recipe, event, scheduling, and communication seeds. These replace the seed fields
in the base configuration. Export the plan and resolved jobs to audit the seeds.
LLM output and external services can still vary despite identical seeds.

The parallelism slider limits concurrent episodes to 1–16. Each episode has its own
simulator, provider accounting, evidence directory, and token budget. Run executes
the configured models, including hosted APIs when selected. Stop requests a halt
at the next episode boundary; it cannot interrupt an already awaited model call.
Resume schedules pending trials as fresh attempts. Completed trials are preserved,
including unsuccessful missions. Technical retries default to zero. Service
restart marks in-flight attempts interrupted and leaves the queue paused.

Browser storage retains the current draft. Saved queues and evidence are retained
in the backend data directory and can be reopened from the saved experiments menu.
Saving unchanged resolved jobs reuses their queue; change the test seed to request
a fresh randomized comparison. Export/import supports portable plan JSON, while
comparison tables export JSON and CSV. A saved plan can be validated through
`POST /api/experiment-plans/preview`; its response includes all resolved jobs.

## Metrics

The report specifies mission success rate, completion steps, API token consumption,
and behavioral variance. The report does not specify a mathematical formula for
behavioral variance, so this implementation defines and versions one explicitly.

| Metric | Definition |
| --- | --- |
| Mission success rate | Mean of completed trial success flags; unsuccessful missions remain in the denominator. |
| Time to completion | Mean first-success simulation tick over successful trials. Unsuccessful trials are censored; their count is shown. |
| Token consumption | Mean charged API tokens per completed trial, including unsuccessful missions. Trials with unknown usage are omitted from this metric. Scripted agents consume zero API tokens. |
| Behavioral variance | At each tick, compare categorical joint action signatures across trials. Sum unbiased one-hot sample variances over signatures, then average over tick positions. Ended trials are padded with END. At least two trials are required. |

An action signature records actor, action, target, source, method, probe, port, and
token reference. Rationales and hidden world truth are excluded. Timing, action
order, and targets affect variance. Identical sequences give zero; two completely
different sequences give one. This measures observed behavioral variation across
randomized conditions, not pure LLM nondeterminism under one fixed world.

All other recorded scalar numeric and boolean engine metrics appear automatically
in the expanded benchmarks table as means. Structured diagnostics remain in the
run evidence. Sample counts are available on table cells and in JSON. Technical
errors and unverified worlds have separate counts and do not enter aggregate
mission statistics. Results are descriptive; differing team sizes, models, or
communication settings introduce additional variables. Existing frozen-study
qualification and statistical analysis workflows remain available through their
existing APIs and CLI commands.

## Code map

- `backend/app/experiment_plans.py`: strict plan contracts, job bounds, seed pairing,
  and expansion through `EpisodeConfig`.
- `backend/app/batches.py`: persistent attempts, bounded asynchronous workers,
  stopping, restart recovery, and optional live-provider execution.
- `backend/app/benchmarks.py`: metric labels, formulas, action signatures, and group
  reducers. Add or adjust named benchmarks here; new scalar engine metrics appear
  automatically without UI changes.
- `frontend/src/experiments/ExperimentPlanner.tsx`: draft and saved-plan lifecycle,
  validation, execution controls, progress, and evidence links.
- `frontend/src/experiments/TestEditor.tsx`: shared environment and per-organization
  editors.
- `frontend/src/experiments/BenchmarkResults.tsx`: registry-driven result tables and
  comparison exports.
- `tests/research/test_experiment_planner.py`: fake-run checks without model calls
  or research trials.
