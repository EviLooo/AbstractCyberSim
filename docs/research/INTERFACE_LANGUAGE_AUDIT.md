# Interface language audit

The interface uses plain names while preserving saved keys and technical records.
This pass checks the supplied project report against the running implementation;
the report is a proposal, so it is not evidence that every proposed tool or
statistical method exists in the app.

| Explanation | Source checked | What the interface should say |
| --- | --- | --- |
| Report metrics | Report sections 4.3, 5.3 and 5.4 | Success rate, completion steps, AI token usage, differences in recorded actions across repeats. The report gives no exact variance formula. |
| Success-only completion time | `evaluation.metrics`, `benchmarks.summarize_batch` | The primary time average uses successes only; unsuccessful missions have a separate count. The restricted-completion metric includes their step limit. |
| Action variation | `benchmarks.action_sequence`, `sequence_variance` | Compare per-step joint submitted action signatures, including actor and parameters. Pad ended runs. No rationale or hidden state is compared. Different environments also cause differences. Variation is not a quality ranking. |
| Random conditions | `experiment_plans.expand_plan` | Distinct trial seeds, shared by teams within the repeat. Different worker counts or actions can consume randomness differently; identical starting numbers do not guarantee identical outcomes. External model output can vary. |
| Budget | `providers.Cognition` request reservation and settlement | Sum of configured budgets, not a hard upper bound or currency quote. New calls are checked against a conservative reservation. Returned usage is charged; unknown usage uses the reserved estimate. |
| Exclusions | `batches.Batch.execute`, `benchmarks.summarize_batch` | Environment setup-check failures are separate from runtime errors. Neither contributes to finished-run averages. Ordinary failed missions do. Excluded worlds must not be double-counted as technical errors. |
| Views | `projection`, `missionProjection`, `decisionProjection`, `timelineProjection`, `routeProjection` | Full-network view is for inspection. Agent views show their own observations and received information; they do not establish team success or reveal hidden defender state. |
| Old evidence | `beliefs`, research evidence settings | Old means past the age threshold, not proven false. A received report is not automatically confirmed. |
| Holding access | Mission contracts and engine mission reducer | Administrator access must persist for consecutive sampled simulation steps. Access loss resets the relevant counter. Steps are not seconds. |
| Feasibility check | `Run.initialize`, engine qualification | A simulator check verifies a completion witness for the setup. This does not prove realistic difficulty or guarantee that the chosen agents will succeed. |
| Programmed versus AI | `providers.Cognition`, `baselines` | Rules do not call a model. Ollama uses the selected local model; OpenAI uses the configured hosted model. |
| Formal comparisons | `evaluation.compare_research`, study workflow | Research comparisons require fixed study bindings and validated worlds. The descriptive planner table does not itself perform a significance test. |
| Replay and resume | `Run`, `Store`, `Batch` | Replay reads saved history. Resuming an interrupted trial creates a new attempt rather than restoring simulator state. |
| Unfinished actions | `Run.persist`, `overviewProjection` | A final snapshot may contain an action still in progress when a teammate achieved the mission. It must say unfinished when the run ended, rather than implying the agent is still running. Display numbering starts at Agent 1; raw `Red_0` identifiers remain in technical records. |

Raw JSON remains available under technical-record disclosures. Raw identifiers
there are intentionally unchanged for reproducibility. Main actions, explanations,
settings, metrics, and errors use display labels rather than those identifiers.

The UI avoids claiming that 50 runs automatically establishes statistical
significance, that all model calls stay strictly below a token estimate, or that
lower action variation proves better behavior.
