# Context engineering for AbstractCyberSim

Reviewed on 6 December 2026.

## Research findings

Context engineering covers instructions, observations, memory, retrieved material,
tool definitions and outputs. Useful context must be selected and presented with
a finite attention budget in mind. Anthropic describes just-in-time retrieval and
compaction, and explains the latency and information-loss trade-offs. We apply
reversible compaction first because the research depends on evidence provenance.
[Anthropic context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)

Tools should have clear boundaries, return useful compact results, and be tested
with representative agent evaluations. Retrieval adds model calls, tool schemas,
and failure modes. A retrieval system must restrict queries to the requesting
agent's snapshot and impose request and response budgets. This implementation
keeps all existing input available, so additional retrieval calls are unnecessary.
[Anthropic tools](https://www.anthropic.com/engineering/writing-tools-for-agents)

Prompt caching benefits from repeated prefixes. Keep stable instructions before
dynamic state. Caching reduces repeated processing cost when the provider supports
it, but context-window occupancy and dynamic-state growth still need management.
We retain this ordering and record the effective instruction hash. No provider
cache hit rate or discount is assumed.
[OpenAI prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching)

Lost in the Middle reports sensitivity to the position of relevant information in
long-context retrieval tasks. This supports testing representations and avoiding
unnecessary repetition. It does not establish equivalent accuracy for this cyber
simulation, this model, or the compact encoding.
[Liu et al., Lost in the Middle](https://arxiv.org/abs/2307.03172)

## Current data flow

1. The engine emits an observation and current native state.
2. PrivateMemory incorporates only the actor's allowed observations. Delivery timing
   governs when peer information becomes visible. It stores hosts, beliefs,
   evidence records, observation history and current sessions.
3. public_view assembles the worker snapshot. Host facts can recur in native state,
   host records, belief records and belief history. Older history grows with a run.
4. Organization adds coordination information. Independent workers use private
   observations. Swarm workers receive delivered peer messages. The hierarchy
   coordinator receives delivered reports and produces assignments. Workers
   receive assignments after delivery. The coordinator owns no native session.
5. Cognition adds the existing suggested action and response schema.
6. The new context core encodes the authorized view. Provider adapters translate
   that result to OpenAI Responses or Ollama chat requests.
7. Existing action validation, ownership checks, accounting and engine admission
   process the resulting decision.

The main checkout also supports OpenAI. The separate PR3 checkout supports Ollama
and has an earlier candidate projection. The context core is identical in both.
In PR3 it runs after candidate projection and before context counting and dispatch.

## Recipe coverage

| Recipe | Information retained |
| --- | --- |
| Linear control | Mission, source ownership, candidates, observed state and all existing history |
| Investigate | Service observations, uncertainty, claims, credential evidence and their provenance |
| Combine | Source-specific reachability, distinct capabilities, tokens, targets and ownership |
| Recover | Timing, stale/conflicting evidence, failed outcomes, lost sessions and mission hold requirements |

The algorithm never uses recipe-specific truth. There is no policy-dependent
ranking, no preferred evidence selection and no cross-actor memory cache. Workers
and coordinator use the same encoder on their separately authorized inputs.
No information is transferred between workers by the compression table.

## Implemented representation

context_mode accepts raw or compact_v1. New/default configurations use compact_v1.
raw reproduces the original input representation. Existing configurations remain
parseable, but configurations that omit this new field select the new default.
Use explicit raw for baseline comparisons and identify the context mode as an
experimental treatment. Do not pool new compact runs with old runs without
accounting for that change.

compact_v1 keeps complete state with two deterministic representations.

* shared stores exact repeated objects or arrays once. A reference points only to
  an entry in the same request. Values must match completely, including origin,
  timing, staleness and conflict flags.
* Arrays of objects with matching keys can use columns and rows. Every field and
  array entry is retained. Missing values are never replaced with null.

The core expands the result and checks equality with the original before any
request is sent. It measures the instruction overhead as well as encoded bytes.
Small inputs or reserved-key collisions use the original representation. Input
objects remain untouched. Scripted decisions bypass the encoder and provider.

All original action parameters and evidence IDs remain literal values. The model
is instructed to resolve input references and emit original parameters. It must
not emit compression references as action fields.

The original authorized input remains in transcripts for existing evidence and
pilot tooling. wire_input stores the model's encoded input. context_encoding
records before/after bytes, application status, version and savings. The recorded
prompt hash identifies the instructions actually sent. Full provider usage
responses remain available for actual token accounting.

The byte limit applies to the encoded user content, as it previously applied to
user content. It is not a token-window guarantee. PR3's existing explicit Ollama
context controls remain available. This work neither raises the window to 256K nor
guarantees a complete run in 4K.

## Offline measurements

Every saved input in both checkouts round-tripped exactly.

| Saved corpus | Inputs | Original bytes | Net bytes saved |
| --- | --- | --- | --- |
| Main checkout | 67 | 4,039,070 | 1,371,884 |
| PR3 checkout | 2 | 28,518 | 5,219 |

Net savings include the extra decoding instructions. These are observations of
existing local artifacts, not a representative experimental sample.

Offline tokenizer comparisons included serialized user content and the added
instructions. Existing system prompts and response schemas were excluded because
they are unchanged. Chat framing and billed provider counts were not measured.

| Corpus | Tokenizer | Original | Compact including instructions | Reduction |
| --- | --- | --- | --- | --- |
| Main | cl100k_base | 1,115,998 | 797,317 | 28.6% |
| Main | o200k_base | 1,140,961 | 815,138 | 28.6% |
| PR3 | cl100k_base | 7,882 | 6,567 | 16.7% |
| PR3 | o200k_base | 8,090 | 6,739 | 16.7% |

These tokenizers are offline approximations for compatible API model families.
They are not Qwen token counts or guaranteed billing figures. tiktoken was
installed in a temporary analysis directory, without a project dependency change.

## Validation and limits

Tests cover exact reconstruction, immutable inputs, reserved-key collisions,
Unicode, distinct evidence timing and provenance, and all four recipes across
independent, swarm and hierarchy shapes with one, two and four workers. Mocked
OpenAI and Ollama tests exercise worker and coordinator entry points and actual
provider usage accounting. Existing PR3 swarm delivery, hierarchy assignment and
citation-gate tests decode the new representation before their existing checks.

This proves information preservation and software behavior under mocks. It does
not prove that a real model interprets the encoded representation equally well.
Semantic accuracy, mission success, cost and latency need paired raw-versus-compact
runs using the same worlds, model, worker counts and budgets. Report failures and
timeouts, not just successful decisions.

No observations or old events were pruned and no lossy summaries were introduced.
History can still grow. Semantic pruning or retrieval should be a separately
versioned treatment with task-quality evaluation. Lossless encoding is the
implemented optimization, not a claim of the smallest possible prompt.

## Operator controls and completed checks

Advanced settings expose Model context with Compact and Original options for LLM
providers. Imported older configurations show Compact unless they explicitly
choose raw. Save a fresh run after changing the mode.

Both frontend production builds passed. The main offline suite passed 159 tests
with 149 engine tests deselected. PR3 provider/context checks passed 26 tests with
3 skips. PR3 swarm, hierarchy and evidence checks passed 37 tests with 2 skips.
Native tests requiring missing private fixtures were skipped. No live provider
inference or scientific episode was performed for this change.

## Action validation correction

Worker and coordinator instructions now state cross-field action requirements.
Each LLM decision may receive one correction after malformed JSON, invalid worker
bindings, or ActionProposal validation failure. The correction carries the same
authorized snapshot, the invalid response when parseable and the validation error.
The model chooses its own replacement action. Transport errors, provider refusals,
context overflow and budget exhaustion propagate without automatic retries.
Both calls use normal accounting and resource limits. Per-actor repair_calls
counts the correction. decision-validation.jsonl records each validation outcome.
A second invalid response ends the run. This prompt and correction change is an
experimental treatment and should be reported when comparing saved runs.
Verification passed 168 offline tests with 149 engine tests deselected.

## Working history policy, 6 December 2026

The common Cognition layer now applies working_v2 history selection before the
existing compact_v1 encoder for non-scripted compact-mode decisions. Raw mode
remains the baseline. This is a new experimental treatment despite the unchanged
configuration selector. Source and prompt hashes plus context_memory.version in
each input identify the representation.

The inline working snapshot retains all supplied current beliefs, conflict flags,
staleness, evidence provenance, native state, candidates, research evidence,
messages and suggested action. Historical arrays retain their last six entries.
Older belief history, belief events and action history are archived within the
authorized decision snapshot. Delivered coordinator report histories use the
same rule. Other fields and message delivery rules are unchanged.

context_memory indexes archives by request-local collection IDs. A bounded
subject preview shows at most 32 host/field pairs and first offsets. The full
archive remains in context-archives.jsonl with actor, role and snapshot hash.
The provider envelope permits either a decision or context_request, never both.
This portable structured-JSON tool protocol works through both existing adapters,
without relying on provider-specific native tool-calling APIs.

The deterministic read handler supports exact host, field and evidence-ID filters,
original-array offsets and up to ten records per read. It returns original
timestamps and provenance. It can access only the archive instance for this
decision. It cannot read files, engine truth, undelivered observations, another
worker, or another snapshot. Read results are logged in context-reads.jsonl.
Archived history is an exact prefix of the previously supplied array. Raw local
memory and native engine state are unchanged.

At most two reads are allowed per decision, each with an 8,000-byte record page
budget. Both pages remain in subsequent inputs when the total context budget
allows it. Oversized records and pages that cannot fit return explicit errors
instead of truncated evidence. Old details remain stored locally but cannot
always be fetched within these per-decision limits. Lack of a result is not
evidence that a fact is absent. No unbounded retrieval loop is possible.

Every retrieval round and the eventual decision are real provider calls with
normal reservation and actual usage settlement. A single existing correction
attempt covers malformed output. Scripted mode makes no provider calls and keeps
its original behavior. The model retains freedom to construct its own action.

On the last saved input of run f38dc7773de749afa802778812c402ef,
encoded JSON fell from 126,495 bytes to 50,156 bytes. o200k_base counted 40,457
tokens in the old user JSON versus approximately 15,874 tokens including the new
retrieval instructions and schema delta. Existing system/schema portions were
held constant. This estimates about 61% fewer tokens before optional reads.
It is not billed usage or a mission-quality comparison. The working view retained
six recent entries and archived 440 older records across its history arrays.

The pure snapshot archive lives in the model-facing layer and has no serialized
engine objects. Provider-layer changes are compatible with the existing
checkpoint compatibility boundary. Resume will use the new history policy.
Task accuracy, mission success and net costs with real retrieval behavior remain
unmeasured. Mandatory current state may still exceed the configured byte limit
in larger worlds. This is not a guarantee of a fixed-size prompt for every world.

## Action contract and reasoning controls, 6 December 2026

The worker and coordinator prompts now share prompts/action_contract.txt, which
is read by the common provider core. It documents the implemented controller
session versus target-shell distinction, target representations, source-host
identity, private scan ownership, credential possession versus validity, action
lifecycle, delayed evidence and mission holds. The research catalog uses explicit
AttemptAccess methods. Legacy ExploitRemoteService behavior is distinguished.

Role prompts describe independent observations, delivered swarm claims and exact
hierarchy assignment identities. They explain failure feedback and uncertainty
without revealing the hidden route or selecting a programmed policy. All recipes
use the same public semantics. Effective prompt hashes include the shared contract.

The UI exposes reasoning_effort with none, low, medium and high for OpenAI
reasoning models. Ollama maps none to think=false and enabled levels to think=true.
Non-thinking local models can reject an enabled request. Nonreasoning OpenAI
models require none. New configs default to none. The UI raises the output
allowance to at least 4,096 when enabling reasoning. Users may raise it further
up to 32,768. The same allowance includes reasoning and the final answer.
Reasoning output usage is billed through existing total-token accounting.

Source guidance
[OpenAI reasoning guide](https://developers.openai.com/api/docs/guides/reasoning)
[Ollama thinking controls](https://docs.ollama.com/capabilities/thinking)

A narrowly reviewed checkpoint migration accepts the previous local execution
fingerprint while populating the new configuration field with its default.
Old checkpoint configs keep reasoning off. Their environment state and stored
usage are preserved. Changing creation settings does not edit a saved run.

These prompt changes and reasoning settings require separate experimental
treatment labels. Mock tests check transport parameters and accounting. They
do not establish improved model strategy or mission success.
