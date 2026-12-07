# AbstractCyberSim development research notebook

Recorded on 6 December 2026. Covers the Codex conversation and development work on 4–6 December 2026.

## Purpose and evidence standard

This notebook records problems, hypotheses, implementation attempts, verification, exploratory outcomes and remaining uncertainties. It is a development record for the graduation project, not the final comparative study.

Evidence comes from source inspection, configuration files, provider transcripts, saved frames and run metadata. Historical observations available only in the conversation are identified as session observations. No API keys are included.

Several implementations changed during the model runs. Resumed branches inherit earlier usage and execution history. Their results cannot be counted as independent fresh trials or used to attribute improvements to one change.

## 1. Project and research objective

The report proposes a modular agent-based cyber simulation in which language models make decisions from partial observations and memory. Its main comparison is centralized Hierarchy versus decentralized Swarm. The implementation also supports Independent agents.

The research asks how organization affects mission success, completion time, token use and behavioral consistency. It predicts stronger adaptation from Swarm in changing scenarios and higher efficiency from Hierarchy in linear scenarios. These remain hypotheses.

Expected deliverables include the simulator, LLM integration, both structures, repeated trials, logs, analysis and reproducible findings. The methodology specifies 50+ trials per structure, while other passages say only 50+ trials. The final study needs an unambiguous sampling plan.

Four metrics are proposed.

| Metric | Definition or unresolved detail |
| --- | --- |
| Mission success rate | Fraction of trials satisfying the mission |
| Time to completion | Simulation steps to success, with failed/censored runs explicitly handled |
| Token consumption | Actual provider input and output usage, with a defined efficiency interpretation |
| Behavioral variance | Requires a precise reproducible calculation |

The report was located outside the working repository at C:/Users/sasok/OneDrive/Grad project/FINAL REPORT.pdf. Midterm final draft.docx and Midterm draft.docx were found in the same folder. The first Word-file read failed because OneDrive was unavailable. The PDF was subsequently readable.

Despite its title, the PDF describes a proposal and an early rule-based Mesa/NetworkX prototype. The later working repository uses CybORG and a React interface. The final report needs to reconcile this architectural evolution.

## 2. Repository and pull requests

### PR #3

The reviewed PR was “feat(cognition): qualify Qwen integration and bound development calibration,” from Yazeedfaris/AbstractCyberSim, research-workbench, at ade459dd85910dee4b3d9c005fb1106a1cd1c23a.

At inspection time, GitHub could merge it into research-workbench without conflicts. Its head and test-merge trees matched. This established source mergeability, not reliable end-to-end execution.

It included Ollama structured-decision changes, candidate projection, pinned token counting, evidence diagnostics, bounded evaluation controls and development calibration tools. It did not include the local OpenAI implementation. Ordinary timeout remained 60 seconds, configurable to 300.

A separate worktree was installed at C:/Users/sasok/Documents/ChatGPT/AbstractCyberSim-pr3. Service dependencies, the isolated CC4 engine and frontend were installed. App startup and HTTP responses were verified. Setup reported a frontend dependency vulnerability. No dependency upgrade was performed as part of that installation.

### PR #1

The older Swarm prompt/parser PR targeted v-0.1. Its modules were absent from PR #3. No simulator call site using those new modules was found. The current workbench already validated responses through the common provider path, so PR #1 was not a dependency for the current system.

### Subsequent observations

A later check found no new PR and confirmed that #3 still pointed at ade459d. This was a dated observation.

The main checkout evolved during the conversation. At documentation time its HEAD was 16f0b5a, with local uncommitted changes. It and the PR3 worktree should not be assumed identical.

- [PR #3](https://github.com/EviLooo/AbstractCyberSim/pull/3)
- [PR #1](https://github.com/EviLooo/AbstractCyberSim/pull/1)

## 3. Hardware and local models

Observed hardware was an Intel Core i7-10700, approximately 32 GB RAM and an RTX 3060 Ti with 8 GB VRAM.

Initially installed models included qwen3.5:27b, qwen3.5:9b-q4_K_M and gemma4:e2b. The PR's qwen3.5:4b was absent. It was downloaded through Ollama and verified at approximately 3.3 GB on disk.

A short neutral benchmark used thinking disabled, 4,096 context tokens and a 128-token output allowance.

| Model | Session observation | Interpretation |
| --- | --- | --- |
| 9B Qwen | 117.74 seconds total, 67.17 seconds loading, 58.13 generation tokens/second | Cold latency exceeded the app default despite fast generation |
| 27B Qwen | Timed out after 150 seconds | No completed generation-speed measurement |
| 4B Qwen | Installed and subsequently used by the simulator | No equivalent standalone benchmark completed |

The benchmark script printed stale previous-response values after the 27B timeout. Those values must not be attributed to the 27B model.

The 4B model was recommended for local batches based on memory fit and the PR configuration. Full-run throughput was not established.

Ollama's load log reported a 262,144-token native training context, while allocating 4,096 tokens for the observed run. The model ceiling does not establish practical speed or memory fit on this PC. A 256K allocation was discussed but not applied.

## 4. Initial context failure and payload inspection

The first Investigate run using 4B Qwen succeeded on its first provider call and received HTTP 400 on the second. The request reached Ollama's server.

The original transcript omitted Ollama's detailed error body. A neutral oversized prompt reproduced an immediate 400 on the same installation, explicitly reporting insufficient context length. This supported the diagnosis without proving the missing original error body.

| Request | Actual reported input tokens | Message-text bytes | Additional observation |
| --- | --- | --- | --- |
| First | 2,200 | 8,619 | 63 output tokens |
| Second | Unknown | 23,953 | Accounting reserved 26,904 |

The reservation used UTF-8 bytes plus schema, output and template allowances. It was not an exact token count. This distinction corrected earlier ambiguity in the conversation.

The input included system instructions, a JSON snapshot and a response schema. The snapshot carried mission, native state, known hosts, beliefs, history, candidates, evidence, messages, local state and suggested action.

Host facts appeared repeatedly in hosts, beliefs.records and beliefs.history. Source inspection located much of this repetition in PrivateMemory.public_view assembling several representations. This identified a layer to improve. It did not establish personal authorship or responsibility.

The early blanket refusal to display this simulation payload was corrected. The first prompt was subsequently shown in full. That refusal was not a repository limitation.

## 5. Environment recipes

| Recipe | Implemented purpose |
| --- | --- |
| Linear control | Reference scenario with import_enabled forced as the service variant |
| Investigate | Infer working actions from uncertain service and artifact evidence |
| Combine | Combine complementary access and token capabilities across two targets |
| Recover | Adapt to an enabled defensive patch/restoration response |

Recipe determines the challenge. Organization separately determines coordination. Changing creation settings builds a new world and does not edit a saved run.

## 6. API configuration, models and cost accounting

The main checkout implemented OpenAI Responses, Ollama and scripted decisions. API connectivity, schema validity, action validity and mission success were treated as separate verification levels.

A key initially placed in the tracked .env.example was moved to the ignored .env file. The template placeholder was restored. tools/start.ps1 was updated to load the key. Keys were never printed.

Model-name text fields were replaced by dropdowns. Ollama choices come from the installed-model endpoint. OpenAI choices are curated. Existing saved identifiers are preserved. A dropdown entry does not establish account access.

GPT-5.4 mini and Nano were considered for cost. OpenAI documentation marked Nano deprecated and recommended GPT-6 Luna. Luna was added and its request settings tested with mocks. Subsequent user-run experiments verified live operation.

Prices and illustrative per-run estimates discussed in the session were dated observations, not measured bills. Future experiments should recheck pricing.

| Model | Standard input price per million tokens discussed | Output price discussed | Lifecycle observation |
| --- | --- | --- | --- |
| GPT-5.4 mini | USD 0.75 | USD 4.50 | Considered before the cheaper replacement was checked |
| GPT-5.4 nano | USD 0.20 | USD 1.25 | Marked deprecated |
| GPT-6 Luna | USD 0.10 | USD 0.50 | Recommended Nano replacement |

The Luna rates cited applied to prompts up to 272K input tokens. The model page reported a 1.05M-token context window. Nano's deprecation page listed shutdown on 1 April 2027. These are historical documentation observations, not promises of future pricing or availability.

Illustrative one-agent estimates initially ranged from approximately USD 0.50–2 with Mini and USD 0.12–0.44 with Nano, using specified hypothetical call counts and prompt sizes. They were not predictions from a completed run. Cache writes, caching, reasoning, corrections and growing prompts affect actual cost.

A referenced earlier chat had verified a standalone OpenAI JSON test. That verification did not mean OpenAI was already integrated into the simulator at that earlier point.

- [OpenAI deprecations](https://developers.openai.com/api/docs/deprecations)
- [Luna model and pricing](https://developers.openai.com/api/docs/models/gpt-6-luna)


The Model tokens display uses provider-reported input plus output usage when present. Unknown outcomes use flagged conservative reservations. Cached tokens remain in token counts even if billed differently. Token totals are not dollar amounts.

## 7. First context optimization

Primary guidance was reviewed from Anthropic, OpenAI and long-context research. The first implementation prioritized reversible deduplication.

- Exact repeated objects and arrays are shared within one request.
- Repeated field names can be encoded as columns and rows.
- Expansion is checked against the original input.
- Small inputs and reserved-key collisions fall back to the original representation.
- Visibility is established before compression.
- Workers and coordinators use the same core before provider dispatch.
- Transcripts record source input, wire input and encoding audit.
- Raw mode remains available as a baseline.

Across 67 saved main-checkout records, net byte savings were about 34%. Offline cl100k_base and o200k_base estimates showed about 28.6% fewer input tokens including decoding instructions. The two original PR3 records showed about 16.7% savings.

These were offline estimates, not billed Qwen counts. Round-trip equality verified preservation of values, not equivalent model understanding.

This version retained all history. It therefore reduced duplication without eliminating unbounded growth.

- [Anthropic context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)
- [Anthropic tool design](https://www.anthropic.com/engineering/writing-tools-for-agents)
- [OpenAI prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching)
- [Lost in the Middle](https://arxiv.org/abs/2307.03172)
- [Detailed implementation notes](CONTEXT_ENGINEERING.md)

## 8. Failure and remedy ledger

| Problem | Evidence | Intervention | Observed verification |
| --- | --- | --- | --- |
| Browser cannot fetch/reach app | No listener at port 8787 | Restart service and check HTTP 200 | Availability restored at those times |
| Qwen empty answer | 512 output tokens used on thinking, empty final content | think=false for structured decisions | Later first decision completed |
| Invalid credential action | credential_login with token_ref=null | Clearer rules and one charged correction | Mock correction tests passed |
| Misleading Finished label | completed with context_limit and success=false | UI shows recorded errors as errored | Frontend build passed |
| Luna output cut off | incomplete/max_output_tokens, 512 output tokens, zero reasoning | One bounded concise correction | Mock recovery and failure tests passed |
| Growing input hits local cap | Preparing tick 65 exceeded 128,000 bytes | Working history and retrieval | Saved large input shrank offline |
| Model loops without success | Repeated failures, inspections and session mistakes | Shared action contract and configurable reasoning | Later single Luna run succeeded |

Transport errors, refusals and invalid decisions remain separate categories. Corrections are charged and bounded. The model chooses its own replacement action.

A candidate-ID-only interface was proposed but not implemented because the user wanted to preserve free action construction.

The 512-token output limit was an application default, separate from the input window. Raising the maximum does not automatically generate the entire allowance.

Backend stoppages were repeatedly remedied by restart. Their underlying lifecycle cause was not established.

## 9. Storage and UI work

The main checkout defaults to artifacts. RESEARCH_DATA_DIR can override it.

- index.sqlite indexes run IDs and metadata.
- runs/<run_id>/ contains config, metadata, frames, events and transcripts.
- Experiment-owned runs may be stored under batches through ownership-aware paths.
- trash/runs/ contains removed standalone runs.
- PR3 has its own default artifacts root.

Deletion, saved-configuration inspection, responsive dialogs and replay/comparison cleanup were carried to PR3 earlier in the session. Deletion moves files to local trash and follows existing study/experiment evidence checks.

Repeated Resume clicks create distinct paused branches. Same-name branches caused confusion. Parent-tick badges were added, while clearer naming remained an open usability issue.

The project was opened in Antigravity IDE when requested. IDE state and backend availability are separate.

## 10. Checkpoint implementation

Originally, saved frames supported replay but not native execution restoration. Errors closed the engine.

New runs checkpoint at initialization and every completed tick. The native interpreter serializes the engine and random states. The service saves memories, organization, queued messages and cognition accounting.

Authenticated manifests cover both state files. The local key is artifacts/.checkpoint-key. Backups need the whole artifacts directory, including the key. A run ZIP alone is not a portable execution checkpoint.

Resume creates a paused branch with parent ID and tick. It restores state without asking the model to repeat earlier decisions. Pressing Run separately initiates future model calls.

Parent usage remains recorded. Calls within an incomplete failing tick can repeat. Restoration does not resume halfway through a model request. Historical runs without checkpoints remain replay-only.

Compatibility checks protect state restoration. Provider/prompt updates are allowed. A reviewed default-field migration later supported reasoning controls. Existing checkpoint configs retain reasoning off.

Native scripted tests compared restored future states with uninterrupted execution for all recipes and Independent, Swarm and Hierarchy. Other checks covered backend restart, corrupted snapshots, API branching, inherited usage and mocked OpenAI failure. Standard CC4 and legacy profiles were checked.

An initial restore failure exposed integer-default versus float-normalization hash differences. The implementation was corrected to compare normalized configuration meaning while preserving original saved identity.

Resumed branches retain lineage and are excluded from ordinary standalone comparisons as independent repetitions.

[Checkpoint details](CHECKPOINT_RESUME.md)

## 11. Working history and retrieval

Run f38dc7773de749afa802778812c402ef stopped at tick 64 while preparing tick 65. The 128,000-byte app limit blocked the request before OpenAI received it.

The last successful input was 187,884 bytes before encoding and 126,495 afterward. Belief history contained 432 records and approximately 118,660 bytes, compared with 37 current belief records.

The revised policy keeps current beliefs, conflicts, provenance, sessions, candidates, evidence and messages inline. Historical arrays keep six recent entries. Older supplied entries are archived and indexed within the authorized decision snapshot.

The model can request history through a structured-JSON envelope before deciding. This common protocol works through both adapters. Workers see their own supplied context. Coordinators see delivered reports. Retrieval cannot inspect engine truth, files or another actor's memory.

Filters support host, field and evidence ID with original array offsets. At most two reads are allowed per decision, with bounded pages and explicit oversized-record/context-budget errors. Every retrieval round is charged and logged.

The full archive stays local, but not every record necessarily fits within per-decision retrieval limits. Large current state can still exceed the cap. Scripted behavior bypasses this model-facing policy.

The last large saved input shrank from 126,495 to 50,156 bytes. Offline o200k_base estimates fell from 40,457 user-input tokens to about 15,874 including retrieval instructions and schema overhead, about 61% before optional reads.

This established size reduction. It did not establish live accuracy or net savings once retrieval calls occur. The policy is identified as working_v2 in the input index and is a changed experimental treatment.

## 12. Diagnosis of the stalled 90-tick run

Run 9df30dbf156d4d0da5be9087fc2e30ee resumed the earlier context-limit branch. It reached tick 90 without success and later became interrupted on service restart.

It matched the selected 47-tick scripted reference in world, scenario, one independent worker and schedule.

The model gained privileged access to public and operational computers, neither being the mission target. It made 17 failed service scans of the target, inspected the starting host eight times and received seven action rejections. It completed 13 inspections overall.

Maintenance leads remained in its latest input. It made no history reads after retrieval was introduced. Missing archived history was not demonstrated as the cause of failure.

The scripted evidence_controller followed its programmed evidence and failure-tracking heuristics to reach the target at tick 47.

The trace suggested an unclear controller/shell contract plus weak use of failure feedback. It did not isolate prompting, memory, reasoning effort or model capability as the sole cause.

## 13. Action contract and reasoning controls

Source inspection confirmed that PrivilegeEscalate and EstablishPivot require an originating controller together with owned target access. InspectArtifacts uses a session local to its target. Previous instructions did not adequately explain this distinction.

The new shared prompts/action_contract.txt defines session/target representations, source_host, scan ownership, credential possession versus validity, action lifecycle, corrections and mission requirements. Research AttemptAccess is distinguished from legacy ExploitRemoteService.

Role prompts cover independent observations, delivered Swarm claims, exact Hierarchy assignments and coordinator visibility. They explain feedback and uncertainty without exposing a hidden route or programmed solution.

OpenAI controls expose Off, Low, Medium and High. Ollama exposes Off/On mapped to think=false/true. Defaults remain off. Enabling reasoning through the UI raises output allowance to at least 4,096. The configurable maximum is 32,768. Reasoning and final answers share the allowance and usage accounting.

Forcing Luna reasoning off had been an untested cost/reliability trade-off. Exposing it made comparison possible.

- [OpenAI reasoning guide](https://developers.openai.com/api/docs/guides/reasoning)
- [Ollama thinking controls](https://docs.ollama.com/capabilities/thinking)

## 14. Exploratory outcomes

These runs share world identity, scenario, team and schedule. Their software histories and model settings differ.

| Measure | Earlier Luna branch | Revised Luna run | Scripted reference |
| --- | --- | --- | --- |
| Run ID | 9df30dbf156d4d0da5be9087fc2e30ee | bca3b159c0274ef9ac1e05a12c9bba50 | 876a3c0baf22450599d56b80c3997fed |
| Outcome | No success by tick 90 | Success at tick 67 | Success at tick 47 |
| Reasoning | Off | Low | Not applicable |
| Output allowance | 512 | 4,096 | Not applicable |
| Invalid actions | 7 | 0 | 0 |
| Completed inspections | 13 | 5 | 5 |
| Failed access attempts | 3 | 3 | 0 |
| Recorded model calls | 68 | 36 | 0 |
| Recorded model tokens | 1,518,923 | 462,038 | 0 |

Branch totals include inherited usage. Adding them to parent totals would double-count expenditure. Unequal run lengths and histories prevent direct attribution of the lower token total to per-decision efficiency.

The revised run used the same gpt-6-luna model. It selected controller IDs correctly, explored maintenance leads, reached the mission target at tick 65 and completed the privilege requirement at tick 67.

OpenAI reported 4,810 reasoning tokens. All 36 decisions passed validation. No corrections or history reads were recorded.

The scripted controller was faster and had no failed access attempts. Luna took a detour and made three failures but completed the mission.

The new run establishes feasibility for one configuration. It establishes neither a success rate nor the causal effect of reasoning. Prompts, context handling, output allowance and reasoning changed together.

Local evidence
- [Revised Luna metadata](../../artifacts/runs/bca3b159c0274ef9ac1e05a12c9bba50/metadata.json)
- [Revised Luna final frame](../../artifacts/runs/bca3b159c0274ef9ac1e05a12c9bba50/frames/000067.json)
- [Earlier Luna metadata](../../artifacts/runs/9df30dbf156d4d0da5be9087fc2e30ee/metadata.json)
- [Scripted metadata](../../artifacts/runs/876a3c0baf22450599d56b80c3997fed/metadata.json)
- [Scripted final frame](../../artifacts/runs/876a3c0baf22450599d56b80c3997fed/frames/000047.json)

These links point to ignored local artifacts and may be unavailable in another clone.

### Earlier diagnostic runs

| Run | Observation |
| --- | --- |
| c9a646d6828244b18fce454932e7d479, PR3 artifacts | Qwen second request received HTTP 400 after two ticks |
| 4a9fe77071b04ac3b99b450cfd989309 | Empty Qwen answer before first action |
| fd845b5e5cca4176afbdcb3935590fb7 | Explicit Ollama prompt-length rejection after tick 1 |
| 890a972e587f461c8da4acdf65916e30 | Invalid credential action stopped tick-43 run |
| 54539229ec514be9a3519e98681d5744 | Luna output limit after tick 16 |
| f38dc7773de749afa802778812c402ef | Local context limit after tick 64 |

Intermediate branches 4d54cfa68a1b4e24beb8cd468643ee58, 3c837fe6fe2d43f2840c73d88f53c5b0 and 00200812d61e443fa6b67bfd26dad82c restored tick 16. They are lineage, not independent trials.

## 15. Related research

The original 2024 tau-bench study found inconsistent multi-step rule-following even among its leading evaluated agents. Cybench found many professional CTF tasks beyond the evaluated agents' capabilities.

Neither evaluates Luna on this simulator. Their scores cannot be used as expected success rates here. A purpose-built scripted policy outperforming an LLM on this finite scenario does not conflict with those studies.

- [tau-bench](https://arxiv.org/abs/2406.12045)
- [Cybench](https://arxiv.org/abs/2408.08926)

## 16. Verification record

Reported offline milestones included 159, 168, 169, 181 and 190 passing tests as the implementation expanded. These counts refer to different source states and selections. They are not additive.

The main checkpoint milestone passed 16 tests. Later targeted tests verified reasoning-default migration. Frontend production builds passed after UI changes.

Mocks checked adapter payloads, usage settlement, refusals, corrections, retrieval bounds, isolation and reasoning settings. Native scripted tests checked actual restoration. Engine tests deselected from broad offline suites must not be described as passed.

The assistant's implementation tests made no paid API calls. The user subsequently ran the actual API experiments above. Mock success does not prove model task quality.

## 17. Open issues and future experimental work

1. Isolate prompt, reasoning and output-budget effects with paired trials.
2. Repeat fresh runs with fixed conditions and identifiable treatment versions.
3. Report failures, censoring, actual input/output/reasoning tokens, cache usage, corrections and retrieval costs.
4. Evaluate retrieval on cases requiring old history. Zero reads in a successful run does not validate retrieval quality.
5. Test current-state growth in larger teams and oversized archived records.
6. Improve branch naming and durable backend launching.
7. Reconcile the report with the implemented architecture and finalize metric definitions.
8. Complete the controlled Hierarchy-versus-Swarm comparison. One-agent results do not answer organizational hypotheses.
9. Review and commit local changes with checkpoint compatibility considered. This notebook does not assert that changes were published or merged.

## 18. Main implementation locations

| File | Responsibility |
| --- | --- |
| backend/app/providers.py | Adapters, correction, working history and retrieval |
| backend/app/context.py | Reversible encoding |
| backend/app/checkpoints.py | Service checkpoint and resume |
| packages/engine_worker/main.py | Native snapshot protocol |
| backend/app/runs.py | Run lifecycle |
| backend/app/storage.py | SQLite and artifact storage |
| backend/app/api.py | Local API and model choices |
| frontend/src/ModelSelect.tsx | Model dropdown |
| frontend/src/ReasoningSettings.tsx | Reasoning controls |
| prompts/action_contract.txt | Shared action semantics |
| prompts/worker.txt and coordinator.txt | Role instructions |
| tests/test_context.py and test_working_context.py | Context contracts |
| tests/test_provider_accounting.py | Provider behavior and accounting |
| tests/research/test_checkpoints.py | Native restoration |

Future entries should record the date, source version, exact run IDs, configuration changes, observed outcomes, counterexamples and unresolved explanations.

## 19. Bounded OpenAI worker parallelism, 6 December 2026

The user requested parallel API workers after examining a four-worker Swarm run
that stopped on its small team budget. That earlier failure was a conservative
reservation check, with 13,520 actual tokens used against a 40,000 team limit.
The budget limit was not raised automatically.

OpenAI worker decisions now share a frozen tick-boundary input phase. Coordinator
decisions remain first in Hierarchy. Worker calls are bounded by worker_parallelism,
defaulting to four, with one available as the serial comparison setting. Calls
remain serial within each worker's retrieval/correction loop.

All worker inputs are assembled before dispatch with the same remaining-team-budget
snapshot. Pending native actions and manual overrides bypass model calls. Results
are joined and applied in actor order before organization gates and native joint
execution. A sibling response cannot enter another worker's input during that tick.

A condition-protected ledger reserves outstanding calls against the shared team
budget. Requests wait when capacity is temporarily reserved by in-flight calls.
They fail only when settled usage leaves insufficient budget for the next full
reservation. Actual usage settles normally. Cancellation with unknown outcomes
retains conservative charges. Reservations are released and waiters notified.

If one worker fails, queued workers abort before dispatch while already active
calls finish and settle. External cancellation cancels and joins all worker tasks.
The native engine does not advance on an incomplete worker batch.

The UI exposes Parallel worker calls in setup and advanced settings. Ollama was
left on the existing serial path. The user is focusing on API-based experiments.
Per-run parallelism does not replace provider rate limits or ensure a specific
speedup. Budget headroom and network/provider behavior can reduce concurrency.

Verification passed 193 offline tests. The five parallelism tests include mocked
native four-worker Swarm and Hierarchy runs, bounded overlap, stable result order,
frozen budgets, overbooking prevention, true exhaustion and cancellation cleanup.
Three targeted checkpoint tests passed. All provider calls in these tests were
mocked. No paid generation was performed.

This changes the request schedule and should be identified in subsequent research
comparisons. Simulation ticks and actual token usage remain separate from wall time.

## 20. First completed four-worker Swarm/Hierarchy pair

Analyzed the experiment-owned runs under batch 67964cc4fd50de5522dd14be9835bd5d,
test d3dd0abf4862b6408b39b996. Swarm run 3ea569b41e67405587bf9ea7290b5167 and
Hierarchy run 71dcc8a18a23473eaf432213aa0bba23 both succeeded. Both had four workers,
Luna low reasoning, 4,096 output tokens and a four-million-token team budget.
Their world identity, scenario, communication configuration, schedule, cognition
settings and code fingerprint matched. Neither had manual intervention.

| Measure | Swarm | Hierarchy |
| --- | --- | --- |
| Success tick | 21 | 32 |
| Model calls | 63 | 136 |
| Actual total model tokens | 1,056,701 | 1,940,314 |
| Reasoning tokens | 6,706 | 16,555 |
| Delivered recipient message copies | 240 | 191 |
| Pending copies at end | 12 | 5 |
| Recorded duplicate-action metric | 8 | 2 |
| Comparable duplicate admissions | 7 | 2 |
| Worker-wait metric | 21 | 57 |
| Delivered message bytes | 327,831 | 1,878,224 |
| Peer evidence references counted | 18 | 13 |
| History reads | 0 | 0 |

Token totals include all actors and coordinator work. Hierarchy's coordinator
made 31 calls using 428,032 tokens, about 22% of its total. Higher costs also
include additional worker rounds and larger report/assignment inputs.

Swarm trajectories diverged after overlapping early discovery.
Red_0 became the decisive actor, entering maintenance host 2, escalating,
creating a controller, then obtaining target access at tick 19 and satisfying
the mission at 21. Red_2 supplied a service probe completed at tick 4 and later
gained public-host access at tick 21. Red_1 and Red_3 mostly scanned and probed
alternative hosts and remained on their original controller.

There is concrete evidence of message information use. Red_0's successful
maintenance-host access at tick 10 cited Red_2:4:18. Its rationale explicitly
linked peer HTTP behavior evidence with its own source-specific service scan.
Red_2 also voluntarily selected Sleep once to avoid competing with delivered
peer access claims. However, backend claim gating imposed additional waits and
lexicographic tie-breaking. Some apparent specialization therefore came from
the fixed organization mechanism rather than solely autonomous LLM coordination.

Red_0 and Red_1 both inspected the entry host at tick 3. All four discovered the
same subnet at tick 1. Several agents scanned or probed the same hosts.
Some source-specific scans are required by the ownership contract. Duplicate
counts should not be interpreted as uniformly avoidable work.

At the end, all Swarm workers had the same six known addresses and five known
hostnames. Their sessions and scan caches remained private and distinct.
Red_0 owned the decisive maintenance controller and privileged target shell.
Red_2 had a separate public-host shell. Red_1 and Red_3 had no additional shells.

Hierarchy distributed work to an entry/public branch, maintenance exploration,
a decisive maintenance/target branch and another scout.
Red_2 was the finisher, obtaining maintenance access at tick 14, escalating at
18, establishing a controller at 22, inspecting at 24, scanning the target at
26, accessing at 29 and completing at 32.
Red_0 supplied initial artifact evidence and later accessed the public host.
Red_1 explored another maintenance host and gained access late in the run.
Red_3 performed reconnaissance and spent substantial time waiting.

At tick 7, Red_2 received relayed Red_0 evidence including the entry artifact
record Red_0:5:20, then completed a maintenance service scan citing that record.
This demonstrates information transfer through the coordinator. It does not
establish that the final outcome would have been impossible without messages.

Hierarchy also showed repeated discovery, repeated failed target checks and
stale/redundant assignments. One assignment created at tick 26 gave Red_2 a
source_host of contractor_network_subnet_server_host_0 with session 1, whose
actual hostname was contractor_network_subnet_user_host_2. The worker explicitly
waited rather than change the assignment parameters. This was a coordinator
identity error.

Eight organization-gate rejections were visible in frames, although the stored
invalid_actions metric reported zero. These actions had been replaced by Sleep
before native submission, exposing a metric coverage gap.

Two tick-3 rejections were attributable to a response-processing bug. Red_0 and
Red_1 returned the exact assignment evidence IDs in the raw provider response.
The worker sanitizer filtered against research_evidence only, which was empty
for those initial native observation records, and removed the IDs. The exact
assignment matcher then rejected the changed actions.
Other rejections included genuinely unassigned actions and changed task/evidence
identities. These cases must not all be called LLM noncompliance.

Both groups ended with converged address/hostname knowledge. Hierarchy workers
each knew ten addresses and six hostnames but retained distinct owned sessions.

Interpretation is limited to one matched exploratory pair. Swarm completed with
fewer ticks and tokens here while allowing more duplicated work. Hierarchy
provided meaningful task distribution and information relay but paid coordinator
and round-trip overhead. Its measured disadvantage was also affected by the
sanitizer bug, worker mismatches and a coordinator parameter error.
Message citations and visible rationales demonstrate observable use, not causal
necessity or access to private internal reasoning. A no-message ablation and
repeated matched trials are needed to establish the benefit quantitatively.
No simulation logic or provider behavior was changed during this analysis.

## 21. Evidence sanitizer and rejection metric correction

The worker sanitizer now accepts evidence IDs from structured private host metadata,
reported host metadata, belief records/history and research evidence. It does not
scan arbitrary note text or copy IDs just because an assignment requests them.
Unknown IDs are still removed. Final ownership, delivery, assignment and evidence
admission checks remain in force. A fixture reproducing the exact native-citation
failure and a mocked-provider four-worker native hierarchy test pass.

New counters record organization_rejections, private_evidence_rejections,
gate_rejections, decision_attempts and rejected_decisions_total, with a versioned
gate definition. Historical frames without explicit stage tags are classified
using their recorded gate reasons. A rejection is counted once even if an older
frame also labels it submitted. The existing native-submission invalid_actions
definition is preserved for callers. The results table uses the all-stage total.

CSV exports and measurement labels include the new counters. Startup backfills
them into saved metadata from frames, without changing actions, token totals or
outcomes. The migration is versioned and idempotent. Historical outcomes remain
outcomes of the old implementation, not retroactively fixed experiments.

## 22. Hierarchy autonomy and interpretation review — 6 December 2026

Code review and discussion clarified that the current hierarchy is centralized
action selection with distributed execution. The coordinator assigns one fully
specified next action per worker, including target, session, source, method and
evidence references. Workers may execute an eligible delivered assignment or
wait; they cannot independently substitute another task. This is not delegation
of a multi-step objective to an autonomous worker.

An actual assignment in saved run 71dcc8a18a23473eaf432213aa0bba23 was issued
at tick 2 to Red_0, due at tick 3: InspectArtifacts on
contractor_network_subnet_user_host_0, session 0, citing Red_0:0:0 and Red_0:1:4.
This is one action, not an instruction to investigate a subnet over several steps.
An individual action may nevertheless take multiple simulation ticks to finish.

Available-action reports describe concrete worker-specific options, not different
global action vocabularies. Workers share action types but differ in observed
targets, owned sessions, source-specific scan caches, credentials and evidence.
Sharing a discovery does not transfer those mechanical capabilities. The
coordinator sees delivered reports rather than live private worker state.

Both coordinator and workers currently make model calls when decisions are
required. The worker's exact-assignment restriction leaves limited decision
freedom, so the additional model call may provide limited value. A deterministic
assignment executor is a plausible alternative, but its cost and accuracy effects
have not been measured. Busy workers already skip fresh decision calls.

Swarm workers choose their own actions from private observations and delivered
peer messages. Communication is automatically generated by the runner. Its access
claim waiting and lexicographic conflict resolution are programmed organization
rules; apparent division of work must not all be attributed to model emergence.

Research implication: the present implementation can compare centralized action
selection with decentralized action selection. It does not support describing the
hierarchy as autonomous workers solving delegated multi-step subproblems. Separate
worker knowledge, access and communication delays still distinguish it from one
agent with unrestricted shared state. This is a construct-validity concern about
the intended research question, not proof that the existing comparison is useless.

Proposed direction discussed with the user: coordinator assigns bounded objectives
(for example, investigate a subnet and report useful access routes); workers choose
their own action sequences, report progress/blockers and request help; coordinator
revises objectives. Before implementation, align this design with the research
question and define comparable scripted and LLM behavior. No autonomy redesign has
been implemented or tested. Existing runs remain historical results for the current
action-assignment architecture and should be distinguished from any future version.

Documentation status: sections 20 and 21 already captured the completed multi-agent
run analysis and sanitizer/metric fixes. This section adds the subsequent autonomy
discussion; it was not recorded contemporaneously with each chat message.

## 23. Seeded Investigate clue placement — 6 December 2026

The report review identified organization as the primary experimental variable.
A proposed first study compares hierarchy and swarm on Investigate with fixed
worker count, model/settings, resource limits, communication and defender policy,
using matched trial seeds. This does not by itself test adaptability under
defensive changes. Success-rate denominators and infrastructure-error handling
must be declared before experiments; repeated trials are not automatic evidence
of statistical significance.

Code inspection corrected an earlier oversimplification: the experiment planner
sets world, recipe, schedule and transport seeds per matched repetition, whereas
changing only standalone world_seed does not change the separate recipe seed.
Legacy Investigate seeded access conditions, cached credential validity and the
two maintenance roles, but always placed a cached credential on the entry host.
The user requested more meaningful seeded clue and route variation while keeping
network size fixed.

Implemented investigation_layout=seeded_v2 for Investigate. Missing fields retain
legacy_v1, and other recipes retain their existing generation behavior. New research
profile defaults and selecting Investigate use seeded_v2. The UI exposes "Clue
placement" so existing saved test configurations can explicitly choose the new
layout. They are not silently migrated, and historical run outcomes remain unchanged.

The new separate deterministic placement stream permutes bridge/archive/app roles
among the two maintenance hosts and the public service host. Exactly one valid
target credential is placed on one of these three reachable machines. Two decoys
(one invalid, one valid only for the other target) occupy two different remaining
locations drawn from entry and the service hosts. The entry need not contain a
credential. All three target-credential notes claim the target scope; validity is
not provided as an observation. All are obtained through ordinary local inspection
and remain actor-owned until genuine evidence delivery permits sharing.

Both possible entry machines contain leads to all three service hosts, in seeded
order, without identifying the useful credential holder or bridge. A bridge-local
target lead moves with the bridge role. Existing seeded target service conditions
remain in force; source_denied requires the selected bridge. Other conditions can
permit a shorter route. Direct HTTP or weak-password success can legitimately make
credential collection unnecessary. The new layout is a finite family of clue/route
placements, not an arbitrary network-topology generator. Device count, mission,
attempt budget and action rules are not increased.

The old credential_variant override is rejected when incompatible with seeded_v2's
fixed one-valid/two-decoy composition. Switching to the new layout in the UI sets
that field to seeded. Privileged placement metadata is recorded in version 2.0
research truth, not worker context. Configuration and source fingerprints distinguish
the new implementation from historical results.

The isolated native feasibility witness now reads the actual credential holder
through legal native actions. It uses privileged selection only for feasibility,
not to steer participating agents. Existing per-world initialization qualification
continues to mark a world unverified when a witness cannot finish within the given
limits, and excludes unverified worlds from evaluation. It does not silently replace
failed seeds or prove that a particular model can discover a solution. Keep such
exclusions visible when reporting experiments.

Verification, with no paid model calls:

- Placement coverage over 100 seeds: deterministic, all three bridge hosts and all
  three valid-credential hosts represented; credential locations are distinct.
- Twelve isolated native witnesses: all four access conditions crossed with each
  possible valid-credential host succeeded. Matched hierarchy/swarm configuration
  changes preserved world identity; initial private views lacked placement truth.
- Scripted four-worker hierarchy and swarm both completed a new source_denied
  fixture, with zero cognition provider calls. This is software acceptance, not
  scientific evidence of success rate across layouts.
- Native inspection/authentication test: exactly three credentials obtained through
  owned inspections, neither decoy authenticated to the target, the valid credential
  did, and another worker did not automatically acquire the credentials.
- New layout suite: eight tests passed across the initial run and added credential
  test. Nine existing native qualification/credential regression tests passed.
- Offline suite: 197 passed, 174 deselected at that run; frontend production build
  passed. Existing unrelated EOF whitespace warning in backend/app/api.py remains.

No autonomous-objective hierarchy redesign or live API experiment was performed.

## 24. Publication of the current system — 6 December 2026

The user requested publishing the complete current application and this notebook
to the repository's main branch. This includes the accumulated UI/provider work,
context handling, reasoning/model controls, checkpoint resume, parallel worker
calls, evidence sanitizer and rejection metrics, and seeded Investigate layouts.
Sections 20–23 record the corresponding observations, corrections and limits.

Before publication, publishable working files and outgoing commit changes were
scanned for the actual private API key and common credential/private-key patterns;
no matches were found. The real API key remains only in the ignored local .env.
.env.example contains placeholders and now explains the startup loading behavior.
Artifacts, provider transcripts, local checkpoint signing keys, virtual environments
and generated frontend builds are excluded by repository ignore rules.

The dirty legacy CybORG dependency contains the already documented Portscan patch,
reproduced by tools/patch_engine.py and engine/patches; no dependency virtual
environment or local experiment directory is published. The parent repository's
pinned dependency revision is retained. Existing validation results are recorded
in section 23. Publication does not establish live API quality, a scientific
comparison outcome, or implementation of autonomous hierarchical subgoals.

## 25. Research-informed hierarchy recommendation — 7 December 2026

The user requested primary research and engineering guidance before selecting a
hierarchy redesign. Sources consulted through the agent-reach/Exa search workflow:

- Anthropic, Building effective agents (19 December 2024):
  https://www.anthropic.com/research/building-effective-agents
  Describes dynamically decomposing tasks and delegating subtasks to worker LLMs,
  while recommending the simplest architecture that evaluation justifies.
- Anthropic, How we built our multi-agent research system (13 June 2025):
  https://www.anthropic.com/research/multi-agent-research-system
  Reports a lead researcher with parallel subagents performing iterative searches.
  Delegation specifies objectives, outputs, tools and boundaries to reduce overlap.
- Microsoft Research, Magentic-One (5 November 2024), and associated paper:
  https://www.microsoft.com/en-us/research/articles/magentic-one-a-generalist-multi-agent-system-for-solving-complex-tasks/
  https://www.microsoft.com/en-us/research/wp-content/uploads/2024/11/MagenticOne.pdf
  Separates planning from progress tracking and revises plans when progress stalls.
  Its implementation is not a prescription for our simulator's parallel schedule.
- LangChain official subagent documentation:
  https://docs.langchain.com/oss/python/langchain/multi-agent/subagents
  Explains centralized delegation, isolated worker context, parallel invocation,
  and autonomous multi-step execution with concise results returned to a supervisor.
  Its default stateless subagents do not fit our persistent native sessions directly.

Recommendation (design inference, not a proven best architecture): one coordinator
plus persistent autonomous workers pursuing bounded objectives. An assignment should
specify objective, scope, observable completion conditions, limits, identity and
lifecycle, instead of a fully specified next native action. Example: investigate a
reported service host and return evidence about useful credentials or onward access.
Workers select their own scans, probes, inspections and access attempts using private
memory and delivered evidence, one action admission per worker per native tick under
the existing schedule. An objective can span multiple ticks without granting extra
actions or unrestricted access. Local retries may adapt within objective boundaries;
blocked or exhausted objectives require a status report rather than indefinite waits.

The leader allocates work, tracks delivered progress and revises objectives. Prefer
calls on new relevant reports, completion, blockage or bounded review intervals over
an unconditional leader call each tick. Reports should distinguish active, completed,
blocked and expired work, with evidence references. Keep worker memory/session state
when updating objectives; do not copy another system's context resets blindly.
Communication still follows worker-to-leader-to-worker delivery, including configured
delays. Neither level receives hidden roles, credential truth or global live progress.

Replace exact-action equality enforcement for this new mode with objective identity,
scope and lifecycle validation while retaining native ownership, evidence and resource
checks. Boundary rules must not contain the winning route or dictate strategy. Explicit
handoff/reassignment handles discoveries outside a worker's task scope. The coordinator
does not execute native actions or grant sessions. A missing objective permits a request
for work and waiting; busy native actions continue to completion.

For the comparison, retain matching worker capabilities, observations, model settings,
mission budgets and trial seeds; charge all leader calls to hierarchy's team budget.
Define equivalent objective handling for scripted baselines without supplying hidden
answers. Version the new architecture and its prompts, preserve old central-action
results separately and validate with scripted/mocked tests before new paid trials.
The current action-level hierarchy remains a legitimate centralized-execution design;
the proposed objective hierarchy better matches the intended two-level autonomy study.
No universal superiority or performance gain is established by these sources.

This entry records research and a proposal only. No hierarchy implementation or API
experiment was changed, and no new GitHub publication was performed in this turn.

## 26. Objective hierarchy implementation — 7 December 2026

Implemented the proposal in §25 on local branch codex/objective-hierarchy.
The detailed contract and usage are in HIERARCHY_OBJECTIVES.md. Organization 2.0
uses provider-independent typed goals and worker decisions. The leader sets scope,
completion goal and limits; the worker chooses successive native actions. Its
decisions no longer have to equal a coordinator-issued ActionProposal. The historical
action_v1 mode remains selected when old configurations omit the new field.
New research-profile defaults and selecting hierarchy use objectives_v2.

Five observable goal types cover local investigation, access, pivot establishment,
privileged access and subnet discovery. Workers retain private memory and sessions,
and report active/completed/blocked states. The runner recognizes completion,
expiration and exhaustion using only the worker's local information. Native busy
actions continue normally; objective limits do not grant extra actions per tick.
Absent or terminal objectives do not trigger repeated idle worker model calls.

The coordinator sees only delivered reports and its own issued intentions. It reviews
new relevant information/status changes or a bounded periodic interval. It can replace
goals, but replacements take effect only upon delivery. Identical goals retain their
original ID, clock and action allowance. Additional cited evidence can be relayed
without restarting a goal. Original self-observed research citations remain forwardable
in long-lived reports; no native session or cache is transferred by a message.

The existing ownership, private-evidence, schema-correction, context retrieval,
token accounting and concurrency checks remain in use. New output contracts work
through the same OpenAI/Ollama cognition adapter. A nested-schema issue was found
during review: the history-retrieval envelope must hoist worker schema definitions
to the JSON document root so references to ActionProposal resolve. Fixed and covered
by a reference-resolution test; no live API call was needed to expose it.

Added a simple delegation-mode selector in New environment and experiment team
settings, saved-configuration mode labels, and a replay table of worker objectives,
status, deadline and action consumption. Replays/checkpoints preserve task state and
review clocks. Delegated-objective metrics and CSV columns distinguish issued goals,
worker-observed completion/blockage/expiry/exhaustion, and planning reviews from
native mission completion and billed calls. Scope-filtered worker candidates reduce
irrelevant action listings without removing mechanically allowed in-scope choices.

The scripted leader maps delivered ranked options to bounded goals; scripted workers
choose their own locally ranked steps within scope. It does not provide hidden route
or credential answers. Swarm rules are unchanged. Objective hierarchy no longer uses
the action-level leader's exact-access reservation gate: overlapping goals and actions
are part of coordination behavior, subject to the shared native resource limits.
This version difference must be disclosed rather than pooling historical outcomes.

Verification performed without paid model requests:

- Scripted four-worker hierarchy completed linear_control, investigate, combine and
  recover fixtures. Checkpoint branches reproduced actions, views, messages and task
  lifecycle after resume. These fixtures are software checks, not success-rate trials.
- Mocked OpenAI Responses transport exercised structured decisions, parallel workers,
  real usage accounting and archived-history envelopes. Workers selected multiple
  different actions under one objective; coordinator calls skipped unchanged rounds.
- Delayed native communication check: with two extra delay ticks, the first report
  arrived at the leader at tick 4, its objective arrived at workers at tick 7, and no
  worker acted on an undelivered objective in ticks 1–6.
- Unit checks cover task identity, scope, aliases, local completion, deadlines,
  exhaustion, no limit refresh on repeated goals/intel, received-only leader state,
  periodic review, correction of out-of-scope outputs and schema reference resolution.
- Offline suite: 205 passed. Focused mixed native/mock/regression selection: 22 passed,
  plus the delayed-delivery test passed. Frontend build and six existing frontend
  projection/planner tests passed. Final focused checks also cover the scoped-input
  and coordinator replay additions.

An intermediate regression run exposed two outdated test harnesses: one decoded packed
model input as plain JSON, and one stored a local monkeypatched method directly on a
checkpointed cognition instance. Corrected the mock decoder and patched the method on
the class, retaining the tests' original assertions; both passed. An offline run raced
a frontend rebuild that temporarily removed dist/assets; rerunning after the build
completed passed all 205 checks. No production behavior was changed for that race.

No autonomous-hierarchy model performance claim is made. Actual API strategy quality
and costs still require new declared paired trials. No paid run or automatic GitHub
push was performed for this implementation.

Final focused rerun passed three native cases covering Investigate resume, mocked
OpenAI transport and delayed delivery after the scoped-input/replay changes.
Delegation selection is also available in advanced settings, with a bounded review
interval control. The final frontend build passed. Restarted the idle backend and
verified its capabilities advertise objectives_v2 with a five-tick review interval;
the workbench returned HTTP 200 and served the final frontend bundle.

## 27. Live objective completion mismatch — 7 December 2026

Read-only diagnosis of run de3e298b3dc44f7cba8358c6d11f7ca9: ten completed
ticks, stopped while deciding tick 11 with "Invalid worker decision after
correction: Completion must be observed locally". No restart or paid model request
was made during diagnosis. The historical run used the original clue layout.

Red_3 received objective:Red_3:6 at tick 7. Its goal was investigate_host on
10.0.74.254, with three non-wait steps and an issuance-based deadline of tick 14.
The coordinator's instructions asked it to investigate the public application for
leads or services and report findings. The worker scanned at tick 8, then completed
a service_behavior probe at tick 10, receiving external_import_accepted. It marked
the objective completed with Sleep, citing its real local probe evidence. The one
correction repeated that completion claim.

The implemented investigate_host completion predicate specifically requires a
successful local InspectArtifacts on the target since delivery. A remote scan/probe
does not satisfy that predicate, even though it fits the coordinator's natural-language
instruction to investigate services. The generic correction said only that completion
must be locally observed; it did not identify the missing inspection requirement.
After two invalid decisions, existing InvalidDecision handling stopped the entire run.

This is a task-contract/instruction ambiguity exposed by live model behavior, plus
brittle whole-run failure on an invalid completion report. It was not an API transport
failure or a token/context-limit rejection. Proposed correction: distinguish remote
service assessment from local artifact inspection with explicit observable completion
criteria in task inputs and specific validation feedback; handle unresolved completion
as an objective-level issue without fabricating success or silently choosing a native
action. No corrective implementation is claimed by this diagnosis entry.

## 28. Completion contract and failure isolation correction — 7 December 2026

Implemented organization version 2.1 after the user's authorization to fix §27 and
related error cases. Remote assess_services and local inspect_artifacts now have
separate, explicit observable completion rules. The original investigate_host name
retains local-inspection semantics as a legacy alias so existing tasks/checkpoints
are not silently reinterpreted as successful remote assessments.

assess_services requires a successful target service scan since task delivery and
a locally delivered, self-observed target probe result since delivery. A timeout can
be an assessment finding, not proof of access. Peer probe evidence and older evidence
do not satisfy that worker-local completion requirement. inspect_artifacts requires
successful owned local inspection. The coordinator receives goal_definitions, and
each worker receives its current completion_requirement plus remaining step/tick
allowances. Prompts distinguish the two types. Validation feedback identifies the
actual missing requirement, rather than merely saying completion is not observed.

The existing one bounded correction remains charged and logged normally. If worker
output is still invalid, the runner executes no model-selected native action, does
not fabricate completion and does not substitute a scripted strategy. It reports
that objective blocked with the exact validation_error for coordinator review, while
allowing the other workers' decisions to finish. This covers persistent premature
completion claims, malformed output, stale objective IDs, out-of-scope actions and
non-Sleep terminal decisions. A new delivered task clears the previous task's error.

If coordinator output remains invalid after correction, no new assignment is invented;
existing goals remain active and a coordinator_protocol_error event is recorded.
The next review receives the prior validation error to aid correction. Global token
and tick budgets still bound unsuccessful attempts. Budget, transport, context and
provider refusal failures are not disguised as successful or blocked decisions.

Added explicit worker-objective and coordinator protocol-error metrics/CSV definitions.
Blocked goals remain distinguishable from protocol faults and from mission success.
Existing task expiry/exhaustion, no-limit-refresh and private-evidence checks remain.

Reviewed compatibility with the saved §27 execution fingerprint
5c9d77a1ac91b9a68750aaf0d58bbb7d0ec9daddc2c69e80c3191999bf18dac6:
native serialized objects and task/state layout are unchanged; the added state fields
are optional and recomputed. That exact fingerprint is allowlisted for resume. A branch
records parent_organization_version=2.0 and current version 2.1. Historical goals retain
their old semantics. This permits resuming the failed run's tick-10 checkpoint without
replaying completed ticks; no paid run was resumed automatically.

Verification without paid model calls: 212 offline tests passed. The focused objective
suite passed 23 cases, including scripted completion of all four recipes, checkpoint
determinism, mocked OpenAI accounting/concurrency, and invalid-output isolation.
Additional native checks passed for remote assessment using actual scan/probe effects
without target login, reviewed-format checkpoint restoration with zero provider calls,
and worker/coordinator failures that leave the team running. Four focused recovery
cases were rerun after the final feedback change. No model decision was replayed via a
live provider and no API budget was increased.

## 29. Comparison with draft PR #4 — 7 December 2026

Read-only GitHub code review of PR #4 (Yazeedfaris/AbstractCyberSim,
feature/hierarchy-v2-objectives, head 754ba77c52ac29a77d38e99eb53f3b5f1bd6f89c):
https://github.com/EviLooo/AbstractCyberSim/pull/4

Compared delegation.py, hierarchy_v2.py and runs.py changes against local 2.1.
The PR has a more flexible delegation contract: free-text model-defined goals and
completion criteria, worker-bound objective identities and explicit revisions,
delivered cancellations, source-controller restrictions and subnet scope membership.
Completion is an attributed worker claim awaiting coordinator review, explicitly
not verified native mission success. Free-form criteria avoid the local finite-goal
bottleneck, but claim-based completion is a different verification choice, not proof
of correctness. This design advantage does not establish better mission outcomes.

Local 2.1 is more operationally complete for the current workflow: native checkpoint
resume, functioning scripted objective baseline, explicit local completion predicates,
invalid-output isolation and visible objective progress. The PR deliberately blocks
V2 checkpoint restore and leaves its scripted leader returning no objectives; its
native witness/performance qualification is explicitly incomplete. Its worker decision
path delegates to validated_decision without the new local per-objective InvalidDecision
recovery wrapper. These differences matter for cost-saving resume and robust trials.

Recommendation: retain the local runtime and consider porting the PR's free-form
delegation and revision/cancellation ideas with explicit separation of completion
claims from verified outcomes. Do not blindly merge overlapping alternative runtimes.
No PR tests or model runs were executed, no files from the PR were installed, and no
claim of comparative mission superiority is supported by this code inspection.

## 30. Modular selectable hierarchy implementations — 7 December 2026

At the user's request, integrated PR #4 as an additional implementation instead of
replacing our hierarchy. The simple and advanced editors now offer Original exact
actions (action_v1), Ours verified goals (objectives_v2, 2.1), and Yazeed/PR #4 flexible
goals (pr4_v2, adaptation pr4-adapted-1.0). The same selector works in standalone
environments and experiment team settings. Review/results screens, saved config,
run metadata and CSV retain implementation identity even when team labels match.

Pinned upstream source is head 754ba77c52ac29a77d38e99eb53f3b5f1bd6f89c. Copied
its delegation contracts, organization logic and separate prompts. Its provider
subclass was not installed: a controller adapter and central hierarchy factory use
the current shared cognition transport, budget reservations/accounting, context
retrieval, validation correction and worker concurrency. Runtime lifecycle hooks
delegate to each controller rather than copying an alternative Run implementation.
HIERARCHY_IMPLEMENTATIONS.md records boundaries, adaptations and comparison usage.

PR mode preserves arbitrary model-written goals and completion criteria, explicit
worker-bound revisions, cancellation on delivery, source-controller restrictions,
subnet target scopes and attributed completion claims. Claims are recorded as
completion_claimed and remain separate from verified delegated completion and native
mission success. Original source/private/citation checks remain; verified accepted
peer citations use the PR's own visible-evidence definition. No typed-goal success
predicate is applied to free-form model criteria.

Adaptations are explicit: common authenticated checkpoint/RNG resume instead of the
draft's unqualified-restore block; shared protocol-error isolation; experiment-planner
availability under existing feasibility/scientific gates; and an unqualified diagnostic
programmed planner, since the draft's programmed leader returned no objectives.
The diagnostic planner uses only delivered ranked reports and the local worker's
observations. It is not claimed to be the author's qualified baseline or real-model
behavior. Already pending native actions still finish across goal changes/cancellation.

Checkpoints serialize PR ownership, revisions, cancellations, progress/claims, review
signatures, error latches and diagnostic state. Scripted and mocked-API branches
reproduce saved actions, observations, messages, coordinator data and worker states.
Reviewed the prior local 2.1 snapshot fingerprint
59b4f6eed0eef37b5da9257a717b1baa05956bea376c161713777fea3e48da6a and allowlisted
it: serialized native/our-controller layouts are unchanged. Existing reviewed 2.0
compatibility remains. Historical implementation labels are populated from config
without rewriting outcomes, token totals or tick histories.

Validation: native scripted PR diagnostics completed Investigate, Combine and Recover;
paired modes produced the same native world identity. Mocked OpenAI transport verified
parallel calls, actual-usage settlement, nested schema references, delivered cancellation,
claim/mission separation and checkpoint replay. Malformed leader/worker outputs used
the common recovery path without aborting healthy peers. Unit checks cover subnet and
source boundaries, identities/revisions, stale commands, cancellation and separate
planner grouping across all three modes. Six existing frontend tests and the production
build passed. A mixed native/mock regression selection passed 19 cases; additional
recovery and reviewed-checkpoint cases passed separately. Offline selection passed
217 tests before the added historical-label test; final verification follows below.

No paid API call, real-model comparative trial, PR merge or GitHub push was performed.
This integration enables the user's planned comparison; it establishes no superiority
of either implementation and does not automatically qualify scientific evaluation.

Final verification: 218 offline tests passed, and seven focused native/mock cases
passed after the final wiring changes. Six frontend tests and the production build
passed. Restarted the idle service and verified HTTP 200, the final frontend bundle,
and successful PR-mode config validation. Startup recovered the prior user run's
objectives_v2 label from its saved config without changing its completed tick-31
outcome. No experiment was started automatically.

## 31. User-requested immediate stop and deletion — 7 December 2026

The user reported unrecognized running experiment attempts c1e946ddd4b04660b5b06dbcd0ff8fdb
and a7d71c8c9c074e97b9e928c1c76ff311 and explicitly requested stopping/deleting them.
Requested stop on their parent queue 56dacbac4bc94600f7dc05643d2e596c first. These
engines belonged to the batch process, not the service's live RunManager, so direct
run-control endpoints correctly refused control. Confirmed the queue became paused,
both attempts and run metadata were stopped, and the executor lock was available.

Removed the two selected jobs and their single test from that queue/planner, moved
their run directories to local trash and removed their index entries. Archived the
pre-removal queue locally for recovery. Four unrelated jobs were preserved. Verified
both requested IDs absent from the run index and the parent stop flag remained true.

The service access log records a prior successful local-client POST to that queue's
execute endpoint. This establishes a start request, but does not identify who or
what triggered it. No claim of user initiation or automatic startup is justified
from that log alone. No model calls were initiated during stop/deletion/diagnosis.

## 32. Isolated test controls and saved-test deletion — 7 December 2026

The user correctly identified a product mismatch: sidebar selection changed only
the editor, while Run experiment submitted all tests and counted their combined
runs. Stop operated on that whole queue. Remove test was a hidden draft edit,
disabled for the last test, and did not delete saved runs.

The main planner now submits, validates and saves only the selected test. Its count,
token budget, progress, results and history are scoped to that test. New starts use
separate per-test queues, with explicit test_id on execute/stop. Backend execution
also filters jobs and live-provider authorization by test ID, and rejects unscoped
planner starts from old browser bundles. Legacy whole-queue CLI/spec execution remains
explicitly available outside the selected-test page. Loading/refreshing uses GETs
only and never starts model work.

Added test-scoped stop flags for legacy shared queues; stopping A leaves B untouched.
Saved-test deletion is visible and can stop the selected test, wait for its current
tick to settle, remove its jobs/planner entry and trash its run artifacts/index rows.
Active sibling executor state is updated on the same event loop, preventing later
queue writes from resurrecting deleted jobs. Frozen-study/evidence protections remain.
The last test can be deleted; the empty queue is hidden and a fresh unsaved editor is
shown. Other tests and their histories remain. Queue backups and deleted run files
stay in local trash. Changes are not applied retroactively to billing or outcomes.

Stopped queued attempts are labeled awaiting explicit restart, not simply Waiting.
The start control explains that unfinished batch jobs create new attempts; checkpoint
resume remains a separate run-view operation. Reviewed and retained checkpoint
compatibility for c4126d393211bceba8da805ebcee231aee6007f57569f32719f9c51a90e10402,
the user's stopped comparison attempts: these changes affect queue/UI control, not
serialized native/controller state.

Validation: 223 offline tests passed. New scheduling tests prove selected-only execution
even with an unrelated live-provider test, independent stop, deletion while a sibling
executes, preservation of sibling queue updates, scoped API protection and deletion of
the last saved test. Frontend test reproduces the reported total: a ten-run workspace
resolves to only two runs for the selected test. All seven frontend checks and the
production build passed. No paid model calls or automatic experiment restarts occurred.

## 33. Credit-aware repetition planning — 7 December 2026

Read saved model response usage and current official OpenAI pricing to advise on
two-worker and four-worker hierarchy-versus-swarm tests. Model requested/returned
was gpt-6-luna, low reasoning, default service tier. Reference:
https://developers.openai.com/api/docs/pricing
Short-context rates per million tokens: input $0.10, cached input $0.01,
30-minute cache writes $0.125, 12-hour writes $0.25, output $0.50. Reasoning tokens
are already included in output. Per-request long-context thresholds must be applied
per request, not to the sum of tokens across the run.

Calculated estimates from actual response receipts, not billing-dashboard charges:
- Fresh four-worker local hierarchy 94722eb92c9e426fae125103c9f1fbaf: success at
  tick 31, 1,201,644 input / 29,726 output tokens, including 226,040 cached and
  975,307 cache-write tokens; estimated $0.13907.
- Historical four-worker swarm 3ea569b41e67405587bf9ea7290b5167: success at tick 21,
  1,042,150 input / 14,551 output, estimated $0.12538. Its files remain in local
  trash; this is a cost reference under older conditions, not a new paired trial.
- Historical stopped swarm a7d71c8c9c074e97b9e928c1c76ff311 had already cost about
  $0.16840 at tick 25; it was not a completed mission and is not a full-run cost.
- PR hierarchy 899b01903a5f4f938e775d6d6e87c4ac: unsuccessful at tick 92,
  estimated $0.47741. Excluded from pricing our chosen hierarchy's typical run.

No completed two-worker OpenAI team run was available in this saved evidence.
Do not assume halving workers halves tokens: path length and coordinator overhead
can change. Conditional planning estimate: $0.15–$0.25 per two-worker matched pair,
$0.25–$0.35 per four-worker matched pair under similar trajectories. Three repetitions
per structure at each worker count would mean six runs per test, twelve total, with
an indicative $1.20–$1.80 total. These ranges are extrapolations, not a guaranteed cap;
long failed trajectories can cost more. Check remaining balance after the two-worker
test before starting the four-worker test; do not run both tests concurrently.

The last user-reported balance was $2.45; the assistant cannot read the live billing
balance. The recommendation is conditional on that still being available and does
not deduct past trials twice. Three seeds per cell is an exploratory sample, not the
original report's 50-plus-trial methodology or a conclusive superiority claim.
No runs were launched, repetition settings changed, or API credits spent to calculate
these estimates.


## 34. Tick timing and USD cost displays (2026-12-07)

New runs record per-tick monotonic processing seconds and cumulative execution time.
Includes model waits, native work and failed steps; excludes initialization, user
pauses, pacing between ticks and checkpoint serialization. Replay shows each tick's
saved duration. Test time averages use finished runs only. No timing enters prompts.

Actual API usage is priced per actor, including Coordinator, retries, repairs and
invalid answers. Standard GPT-6 Luna USD rates per million: input .10, cached .01,
30m writes .125, 12h writes .25, output .50. Above 272K input tokens per request,
input/cache rates double and output rises 1.5x. Source:
https://developers.openai.com/api/docs/pricing . Rate version: openai-standard-2026-12-07.
Reasoning tokens are already counted as output. Missing usage, unknown model rates,
unsupported tiers and malformed cache buckets yield unknown, not zero. These are
usage-based USD estimates; invoices and the live credit balance are not accessible.
Scripted agents cost zero. Historical runs are left unchanged and display --.

Run UI shows tick duration, total execution time, total cost and cost by agent.
Tests show average execution seconds, summed costs by team and an overall sum,
including failed/stopped attempts. Any unpriced attempt makes its total unknown.
CSV/JSON include the measurements. Resumed new runs preserve inherited expenditures
and active time; legacy resumes keep these fields unavailable. The pre-change
execution fingerprint is reviewed and accepted: no native/organization behavior changed.
Validation uses scripted native runs and mocked HTTP, never paid model calls.

Validation outcome: 41 native/checkpoint/integration tests passed; 39 focused accounting, timing, concurrency and queue-control tests passed (overlapping coverage); 22 frontend checks passed; production build passed. Restarted idle backend and verified HTTP 200, current UI bundle, and null historical timing/cost values via saved-results API. No paid API calls or user experiments launched.

## 35. Windows checkpoint configuration mismatch (2026-12-07)

The billing-interrupted runs could not resume because RunManager read UTF-8 config.json with the Windows cp1252 default. Middle-dot separators in the generated run name became different characters, so strict config equality correctly rejected the misdecoded configuration. Fixed explicit UTF-8 reads for configuration and checkpoint JSON; kept signature, configuration and engine compatibility checks. Added a Windows-default-encoding regression using a Unicode run name; targeted checkpoint tests passed (3). Authenticated real checkpoints are validated in temporary storage with HTTP blocked; original runs remain unchanged. Accepted the reviewed pre-fix execution fingerprint because only JSON decoding changed, without changing stored state or decisions. No paid API calls.


## 36. One continuation path and test-linked resume (2026-12-07)

User rejected branch-producing resume and requested duplicate cleanup. Audited the
three billing-interrupted four-worker test families. No duplicate remained running.
Consolidated four resumed copies into their original test run IDs, preserving the
hierarchy success at tick 38, swarm repeat 1 at tick 50 and swarm repeat 2 at tick 53.
Archived four duplicate entries plus two failed restore artifacts. Before mutation,
backed up complete original run evidence and queue JSON under
artifacts/trash/resume-consolidation/20261207T103131Z. Merged only incremental provider
logs and copied new native checkpoints, re-signing canonical identity manifests;
incurred usage is retained once. Older unrelated research runs were untouched.

Resume now restores latest checkpoint in place, keeps test/job/attempt ownership,
and is idempotent under repeated/concurrent clicks. It creates no new indexed run.
Finished missions and earlier replay ticks cannot be restarted through Resume.
A superseded attempt cannot resume. Queue state/metrics follow the original run
through pause, continuation, errors and completion. The UI updates the existing run
instead of adding a branch; old duplicated links resolve to their canonical IDs.
Test queue restart of pending native attempts is blocked to avoid a second entrance
that starts fresh copies; the user must continue their saved original run.

The two swarm runs remain at their existing four-million-token cap. No budget was
raised, paid calls launched or finished experiment restarted. Deterministic
checkpoint-fork comparisons use an explicit test-only helper, not a user-facing API.

Validation: 47 focused tests passed; 27 checkpoint/in-place/queue checks passed in an overlapping suite; 22 frontend checks and production build passed. Final guard and deletion checks passed (8). Verified all three canonical checkpoint HMACs and exact agreement between run and test-row metrics. No active runs remain. Original-run snapshots, duplicate evidence and failed restores are archived reversibly. No paid calls were made.


## 37. Remove the disabled-Resume dead end at a token cap (2026-12-07)

User correctly reported that the previous safeguard left both swarm runs with a
disabled Resume button and no continuation path. Resume is now available on a
budget-limited run. It opens an explicit total-token allowance form, proposing an
additional million within the existing ten-million configuration bound. The user
must apply the new allowance, then press Run separately; neither opening the form
nor applying it makes model calls. No existing run allowance was changed by this fix.

The shared cognition adapter enforces the effective allowance. Original config.json,
config hash, mission state and checkpoint compatibility checks remain unchanged;
effective allowance and a timestamped extension history are persisted separately.
Future checkpoints/resumes preserve the effective cap and original incurred usage.
The same run/test attempt continues, with no new branch. Test results identify
extended-budget runs so they are not silently presented as equal-budget comparisons.
Validation uses scripted runs and mocked HTTP only, including persistence across a
second checkpoint continuation and no extra rows on repeated Resume.

Validation outcome: 43 scripted/native/mock accounting, continuation, concurrency and pricing checks passed; production UI build passed. No existing allowance was increased, no experiment was resumed or started, and no paid API calls were made.


## 38. Live status and complete accounting after stop/resume (2026-12-07)

User reported stale Finished/error rows until reload and blank resumed-run costs.
Root causes: planner polling was conditional on its cached running flag, Results
was a one-shot snapshot, and a known pre-generation HTTP 429 quota rejection was
recorded as unknown usage/cost. That unknown persisted across checkpoint accounting,
excluding the run from token averages and making the entire test cost unknown.

Both saved views now refresh regardless of cached terminal state and immediately
on focus/visibility, cancel stale selection responses and keep selectors usable
for read-only navigation. Run frame refresh also observes status changes. Paused,
interrupted and token-limit labels agree with run history rather than showing a
misleading Finished link. Original test attempt end timestamps clear on continuation
and excluded setup checks retain their excluded state.

The shared adapter recognizes authenticated HTTP 429 quota/rate-limit error receipts
that rejected generation and records zero token usage and zero USD for that request.
Timeouts and ambiguous failures remain unknown. Complete historical receipt sets
reconcile tracked run/agent costs and usage once, preserving previous counters in
accounting_adjustments. Raw receipts and environment state remain unchanged. Incomplete
or inherited-only receipt histories are not treated as complete. Same-run restoration
reconciles full receipts before inheriting accounting, avoiding stale unknown counts
from earlier snapshots. No token cap or mission outcome is changed.

Time metrics survive interruption/recovery and subsequent resumes. Unknown USD totals
show their known subtotal with ≥ instead of hiding all prior expenditure. CSV exports
separate full cost, known subtotal and unknown-call counts. Historical runs without
tracking are still not fabricated. Partial totals are explicitly not invoices.
Validation uses scripted native engines and mocked API errors only; no paid calls.

Verification: 46 backend accounting/resume/concurrency checks passed; 25 frontend checks passed; a targeted native recovery check confirmed cumulative seconds survive interruption. Production build and restarted service passed. Verified live saved swarm costs now resolve to USD estimates 0.55535515 and 1.059209935; four-worker test total 1.97562136, with three usable token-usage samples per structure. Tick counts, mission outcomes and effective allowances were unchanged. No active experiment was interrupted and no paid model calls were made.
