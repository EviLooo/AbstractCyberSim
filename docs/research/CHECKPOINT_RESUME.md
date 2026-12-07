# Continuing a saved simulation

Resume restores the latest completed checkpoint into the SAME run ID and saved
folder. It does not create a branch or independent repetition. It prepares the run
paused; Run or Step explicitly continues execution. Repeated and concurrent Resume
requests reuse the same run. Earlier ticks are replay-only. Completed missions
cannot resume. Token budgets and resource limits remain in force; replenishing
OpenAI credits does not raise the configured per-run token budget. When that limit is reached, Resume offers an explicit new total allowance (up to 10 million). Applying it prepares the same run paused. The immutable experiment configuration stays intact; effective allowance and extension history are stored separately and restored on later continuations. Extended-budget results are identified in test results.

Test ownership and attempt ID are retained. Status, metrics and costs update the
original test row throughout continuation. An older superseded attempt cannot be
resumed. The test queue cannot restart existing interrupted runs as fresh copies;
open the saved run and Resume instead. New tests/settings remain separate experiments.

Checkpoints include native engine/RNG state, private memories, organization state,
message delivery queues and provider accounting. Earlier completed ticks are not
replayed through a model. Calls within an incomplete failing tick may be repeated.
All incurred usage, unknown reservations and costs remain accounted for. Continuation
never refunds expenditures. Resume itself makes no model call; future outputs can vary.

Local HMAC signatures and file hashes authenticate checkpoint members. Keep the
artifacts/.checkpoint-key with backups. Configuration, execution compatibility and
native version checks remain enforced. Files are read explicitly as UTF-8 on Windows.
Historical runs without checkpoints are replay-only. Resume is not pickle upload.

POST /api/runs/{run_id}/resume optionally accepts tick, which must match the latest
checkpoint. Legacy duplicated run links are routed to their consolidated canonical
run through artifacts/run-aliases.json. Archived copies and pre-consolidation evidence
remain under artifacts/trash; the visible test contains one canonical run per repeat.

Verification uses scripted native engines and mocked HTTP only. Test-only snapshot
copies support deterministic state comparisons; no public branch operation exists.
