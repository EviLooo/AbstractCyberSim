# AI Cognition scientific readiness: Phase 1 research note, v1

**NOT A FROZEN HELD-OUT STUDY PROTOCOL.**

This is an offline diagnostic and treatment-interpretation note. It does not
authorize inference, native episodes, a scientific comparison, or a held-out
study. Authority: [Revised Graduation Plan](REVISED_GRADUATION_PLAN.md), especially
sections 13–15. Source reviewed: `research-workbench` at
`fedc1ec66991cb3ffa16d6b5072e708fb38a0ac9`, plus the three Phase 1 additions.
Existing source, prompts, configuration, metric versions and qualification
artifacts remain unchanged. This note makes the guidance in the current concrete
treatment explicit; it does not retroactively turn developmental results into
an independently planned or frozen scientific treatment.

## 1. Primary treatment identity

**Qwen with Organizational Guidance**

Diagnostic treatment ID: `qwen_organizational_guidance_v1`. The qualified local
model is Qwen `qwen3.5:4b`; full runtime/model/configuration fingerprints remain
those in each original run manifest. The label alone is not a complete freeze.

### What the implementation supplies

* `PrivateMemory.public_view()` exposes recipient-local observations, retained
  evidence, history, legitimately delivered messages, owned native resources and
  public catalog data. Research `eligible_candidates` are mechanically eligible
  action identities from `research_agents.candidates()`: action, target and the
  applicable source/session/method/probe/port/token identity. They are not hidden
  truth, proof of successful access, or a learned strategy. Eligibility can change
  as observations, owned resources and local history change.
* For a research LLM provider, `Organization.options()` returns mechanical
  candidates without `ResearchPolicy` strategy ranking. Nevertheless,
  `Organization.preferred()` selects a recommendation. `Cognition.worker()` adds
  that recommendation to the actual model input as **`suggested_action`**.
  Candidate projection changes representation reversibly; it does not remove
  this recommendation or its organizational guidance.
* Independent preference uses the first available local option. Swarm preference
  considers only delivered, unexpired claims, deterministic claimant tie-breaking
  and local ordering (technical stage/hash under the legacy preference setting;
  option position/hash otherwise). It is not a shared omniscient allocator.
* Hierarchy preference is an eligible delivered coordinator assignment or Sleep.
  The sessionless coordinator receives delivered worker reports and invokes
  `Cognition.coordinator()` to propose worker-bound assignments. Source identity,
  mechanical prerequisites and visible original evidence must remain valid;
  delivery is through the normal MessageBus, not instant shared memory.

### What Qwen decides and what gates enforce

Qwen returns the action object and its optional rationale/citations; the
coordinator returns worker-keyed action assignments. These are genuine provider
decisions, but they are **guided**. The worker can return a different proposal,
but it is not necessarily admissible: Pydantic schema validation, worker binding,
owned controller/session/cache/credential conditions, candidate eligibility,
organization rules and native execution gates still apply. Hierarchy additionally
requires a valid eligible delivered task match. Worker format repair is bounded,
charged and logged; provider errors are not a license for an undocumented scripted
success fallback.

Citation gates check visibility/authorization of supplied original evidence IDs.
They do not establish that every visible citation supports the selected target,
source or method. Mixed visible references and an empty optional list remain
permitted; these diagnostics deliberately do not change that contract.

The four recent successful Swarm decisions matched the recommendation's action
identity. This is observed agreement, **not proof that Qwen copied it**. These
qualifications establish neither independent LLM planning nor organizational
superiority, mission success, causal benefit from peer information, or optimality.

### Optional future no-suggestion diagnostic

Reserve the separate label `qwen_no_suggestion_diagnostic_v1` for an explicitly
authorized no-suggestion ablation. It is **not implemented, enabled or run** here
and is not the primary treatment. Such a diagnostic would need matched worlds,
private evidence, schemas, budgets, scheduling and model identity, plus explicit
source/configuration fingerprints. Removing a suggestion is a different treatment,
not a silent correction to historical results.

## 2. Offline citation diagnostic v1

API: `backend.app.citation_diagnostics.diagnose_citations(proposal, memory,
registry=None)`, where `registry` is keyword-only. Output version is
`citation_diagnostics_v1`. Pass an already parsed proposal and the **recipient's
PrivateMemory at decision time, before applying that decision's action**. Do not
substitute a post-action frame even if it has the same tick number.

The function performs no I/O, inference, execution, admission, memory mutation,
or metric update. Production code does not import it. An external offline caller
may serialize the returned JSON-ready receipt separately from original metrics.

### Canonical authorization and provenance

* `citation_evidence_ids()` supplies the existing visibility boundary: own
  delivered observations, or engine-accepted peer IDs with retained per-record
  recipient projections and a receipt time no later than the decision.
* Contents come from the exact own observation or the peer's projected ledger
  records, matched by original ID, origin, host, observation and receipt time.
  Merged `reported_hosts` facts are not attributed to every citation on that host.
* An optional original-observation registry cross-checks actor and observation
  time, and distinguishes a known-but-undelivered reference from an unknown one.
  **Its hidden contents never supply relevance or agent knowledge.** No new
  researcher truth is inserted into the decision input.
* The receipt reports authorization separately from ID/source consistency,
  observation/receipt timing, age and available detail. Statuses distinguish
  `authorized`, `invalid_provenance`, `not_yet_received`, `invalid_timing`,
  `missing_source_record`, `undelivered_or_unaccepted`, `unknown_or_forged`.
  Unknown does not prove intentional forgery. Source consistency is not a
  cryptographic authenticity or observation-truth claim.
* Metadata-only retained peer bindings can establish which host an authorized
  record concerns, but cannot invent the fields it contained. Missing content
  remains `insufficient_evidence`.

### Structural relevance, not complete semantic entailment

Each citation exposes target, source, method/probe and credential relevance as
`related`, `unrelated`, `insufficient` or `not_applicable`.

* All hosts in a multi-host observation are retained. Hostname/IP identity is
  resolved only from this recipient's retained facts. Sharing a subnet never
  makes different hosts aliases. A recorded subnet can support an explicitly
  subnet-targeted decision, not arbitrary services on another host.
* `direct_target_support` means support for the **listed facts about that target**,
  not sufficient justification of the entire action. `supported_facts`, explicit
  observed ports and recorded probe responses specify its scope. Otherwise the
  receipt distinguishes `source_only`, `unrelated` and `insufficient_evidence`.
* Address/identity evidence is not service, vulnerability, scan completion or
  exploit-success evidence. Services require explicit retained process connection
  ports. Probe relevance matches the recorded probe/port and source when
  applicable (`web_rfi`: service behavior/80; SSH and credential login: auth
  policy/22). A negative/refused response remains negative even when relevant.
* Structured artifact leads may identify a target. A matching token reference and
  claimed scope describe a credential claim, **not** its true validity or current
  possession. `credential_possessed_in_own_view` is reported separately. No
  session, ownership, scan cache or forwarding right is transferred by diagnosis.
* Original observation and receipt ticks remain distinct. Staleness uses the
  existing ledger threshold; conflict/supersession uses retained ledger metadata.
  Stale, revised or conflicting does not mean false. Without a temporal ledger,
  staleness is unknown, not automatically false.

Free-text rationale entailment, arbitrary artifact prose, evidence credibility,
task optimality and causal decision influence are outside this structural v1.
`justification_sufficiency` is explicitly not established. Manual calibration or
another independently versioned semantic diagnostic is required before stronger
claims are justified.

### Separate denominators and reproducibility

Receipts retain citation occurrences in original order, unique citation count and
an explicit empty-list flag. Separate sorted sets report all authorized visible
peer IDs, target-related visible peer IDs and actually cited visible peer IDs.
They cover address evidence as well as retained probe/artifact evidence; a visible
ID is never itself counted as actual causal use. These are **new diagnostics**,
not replacements for `peer_evidence_uses`.

Identical parsed proposals, decision-time memories, registry metadata and version
produce identical JSON-ready receipts and `diagnostic_sha256` (canonical sorted
JSON excluding the hash itself). No wall clock, randomness or model call is used.
An archived analysis should also retain source/configuration hashes and input
identities; the output hash alone does not recreate missing input evidence.

## 3. Relationship to the nine evaluation dimensions

The current reducers remain `evaluation.metrics` formula `1.0`, mission formula
`1.0`, behavior diagnostics `1.0`, and `research_metrics_v1.1`. The comparison
reducer remains `research_comparison_v1`. No existing definition, historical
number, outcome, UI or stored result is changed.

| Evaluation dimension | Current measured scope and limit | Phase 1 effect |
| --- | --- | --- |
| Mission success | Native qualifying access plus required dwell/mission rules. Technical first-action qualification is not mission completion. | None. |
| Completion effort | Observed native ticks, admitted/completed access attempts, restricted completion ticks and censoring at declared horizon. Early-stop qualification is not a complete evaluation horizon. | None. |
| Investigation effort | Completed probes and inspections; more investigations alone does not mean better reasoning. | None. |
| Wasted Attempts | Conservative unchanged repeated access signature/actor/epoch without newly cited typed evidence; signature includes source/method/token. It does not establish semantic relevance or justified expected state change. | None; citation relevance is available separately for interpretation. |
| Coordination Cost | Recipient-copy bytes, reports/claims/assignments, waits, comparable duplicate admissions and observed relays. Transport volume is not causal benefit. | None; no new model-token or transport cost. |
| Recovery | Observed loss/change to renewed valid progress/access; absent disruption and censored recovery remain separate. | None. |
| Information Quality | Evidence age at use, stale-use/conflict/refresh proxies over recorded typed evidence. Age/conflict is not truth accuracy. | New separate structural citation/visibility receipts; no redefinition of information metrics. |
| Model cost | All worker/coordinator/repair usage, known actual tokens versus conservative unknown reservations and latency. | None; offline diagnosis makes no provider calls. |
| Mechanism Behavior | Observed method/source changes and evidence/message/reassignment traces; changes or rationale alone do not prove evidence caused the choice. | Additional provenance and target/source/method scope for interpretation, not a causal mechanism score. |

In particular, existing `peer_evidence_uses` counts citations present in the
recipient's `research_evidence` with kind `probe` or `artifact` and peer origin.
It does **not** include every visible address-bearing reference; an evidence-ID
dictionary can also collapse multiple typed records. It checks neither per-target
entailment nor causal influence. Keep its historical zeros and version intact.

The Evaluation Matrix remains an experimental planning/comparison interface.
These receipts do not create observations for unexecuted cells or qualify a
matrix as a completed scientific study. Phase 1 does not wire a new UI, reducer,
runtime callback or automatic evidence exporter.

## 4. Historical evidence and calibration fixtures

The local successful Swarm source is:

`.local/swarm-llm-pilot/97f43d26635e4f12a0c3ad2fda6cfac4/runs/3b50a7fc62294dc7817986a3aa2571a4/`

Four genuine worker HTTP decisions, two native ticks, initial discovery followed
by two native service-discovery completions, delivered peer messages, and saved
follow-up observations qualified the technical mechanism. No coordinator or
scripted fallback is asserted for this run. Original mission success is false.

At tick 2, Red_0 cited visible `Red_1:0:1`, which concerns the entry/source host,
not its selected service-discovery target. Authorization passed, but target
relevance is **unrelated** (`source_only` support). The visible discovery reference
`Red_1:1:3` is related to that target's address; it does not establish services or
vulnerabilities. Testing this alternative citation is a labelled offline
counterfactual, **not a claim Qwen actually selected it**. Red_1 actually cited its
own `Red_1:1:3` address discovery. Four decisions matched suggested action
identities; neither agreement nor message visibility proves causal influence.

On unchanged frames the v1.1 reducer still returns `peer_evidence_uses = 0`;
the separate diagnostic identifies one cited authorized peer reference across
these decisions. These are different denominators/scopes, not contradictory
recalculations of one metric.

Independent run `bbc37fd3589842908f16f2dce7fa6d25` and Hierarchy run
`c4ce70b9009746bd8497fd201ae9f702` are prior technical qualifications, not
matched scientific observations. They used different execution/call profiles
and historical settings. Their first-action success, Swarm qualification and
native TRUE outcomes cannot establish a mission-success rate or architecture
ranking. Preserve the original manifests, prompts, settings and outcomes.

Tests cover synthetic deterministic edge cases and read-only reconstruction of
the four saved Swarm decisions at their pre-action boundary. The saved-evidence
tests skip explicitly if the optional ignored local history is absent; they do
not download evidence or generate replacement runs. Synthetic cases still run.
Historical artifacts are not copied into Git.

## 5. Phase 2 prerequisites and claims still requiring experiments

Existing study freeze, bounded scheduling and comparison code is present; do not
describe it as absent. Phase 2 must review and qualify its use for the declared
live treatment, rather than use the early-stop qualification tools as scientific
executors. Outstanding scientific work includes:

1. Team/supervisor approval of the guided-treatment identity, structural diagnostic
   scope and interpretation; hand-reviewed calibration of address, source, method,
   multi-host, temporal and credential cases. Phase 1 tests are software checks,
   not expert annotations or construct-validity evidence.
2. A separately approved development/validation/held-out protocol using existing
   freeze tooling: meaningful world/dependency splits, paired placements/seeds,
   exact source/model/prompt/context/counter/organization fingerprints, endpoints,
   failure/censoring/technical-retry rules and a justified sample plan. This note
   does not freeze a sample size or authorize experiments.
3. Equivalent architecture resources and scheduling, common scientific runtime
   rules, full-horizon mission outcomes and total worker/leader/repair accounting.
   Independent/Hierarchy/Swarm qualification timeout/call limits differ and cannot
   be compared as-is for efficiency. Review the existing bounded study executor's
   live configuration before use; keep qualification evidence separate.
4. Qualify additional worker counts/configurations if chosen for the study;
   two-worker qualification does not automatically qualify four-worker live use.
   Check practical CPU/RAM/cost feasibility before committing to a study size.
5. Keep new diagnostic versions separate from legacy results and document input
   reconstruction limitations (especially metadata-only peer records). No silent
   score migration, gateway relaxation, hidden-evidence insertion or observation
   deletion is justified by this note.

Only paired controlled experiments can assess organizational advantage, evidence
benefit, adaptation quality, failure rates and efficiency. A separately approved
no-suggestion ablation could assess sensitivity to guidance; it is not performed
by these offline diagnostics. No scientific superiority, mission completion or
independent planning claim is closed by Phase 1.

## 6. Offline verification

From the repository root, with the existing environment:

```powershell
.\.venv\Scripts\python.exe -B -m pytest tests/research/test_citation_diagnostics.py -v -p no:cacheprovider
```

Relevant regression families: shared citation contract, candidate projection,
mocked token counting, provider accounting/context policy, organization admission,
bounded Independent/Hierarchy/Swarm tools, temporal beliefs, schema/transport and
research metric reducers. Exclude native `engine` tests and tests needing actual
local token-counter HTTP/runtime checks for this offline-only task. No Ollama,
CybORG episode, new dependencies or historical mutation is necessary.
