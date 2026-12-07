# Hierarchy V2 — objective delegation, development V1

Implemented against verified team `main` at
`08c95c835b66ab0b6bdadca3bbd261516d6dbe7b` (2026-12-07).
Section 22 of DEVELOPMENT_RESEARCH_LOG.md motivates this distinct treatment.
Existing results are not reinterpreted or migrated.

## Opt-in and boundaries

`team.architecture="hierarchy"` and
`team.hierarchy_mode="objective_delegation_v2"` opt in. Default is
`action_assignment_v1`. V2 currently accepts only schema 2.0 research-profile
**exploration** configurations. Evaluation jobs/Study expansion reject it;
it is not an approved scientific treatment. Swarm/Independent reject the V2 flag.
There is no new UI selector in this increment; use an explicitly reviewed JSON
configuration through existing validation/API. No cloud adapter, parallel request
scheduler, context encoder, native engine or existing role prompt was changed.

Coordinator assigns a `DelegatedObjective`: version, immutable worker binding,
objective ID, increasing per-worker revision, goal text, allowed observed target/
subnet scope, recipient-owned controller hosts, delivered evidence IDs,
assignment tick, expiry (at most 50 ticks), completion criteria and reporting on
each decision. The contract has **no** ActionProposal/action/session/method/token
field. Text instructions forbid exact-action sequences; semantic goal quality
has not been qualified with a model.

Scope targets must appear in legitimately delivered reports; controllers must
belong to the recipient's report. No unseen map, private peer memory or hidden
mission truth is consulted. Original evidence IDs retain their native source;
observation/receipt timestamps stay in the ordinary memory/report/transport
records. A goal itself grants no session, cache or credential. Any imported
evidence still passes the unchanged native registry and research ingestion rules;
an action may use a credential only if it is in the recipient's native possession.
Advertising a peer token in a report is not possession or permission.

## Real execution path

`Run.advance -> GoalOrganization.coordinator_view -> GoalCognition.coordinator`
uses delivered reports only. Validated objectives enter the existing MessageBus
as `kind="objective"`. They obey its topology, delay, expiry, loss and capacity
rules. Evidence relay uses the existing engine registry/ingest gate, restricted
to received evidence and the original observation clock. No engine code changed.

Until a valid objective and its cited evidence actually reach the worker, it
waits and makes no worker model call. The authorized private snapshot then gains
the delivered objective and its scoped mechanically eligible candidates. There
is **no suggested_action** in the V2 provider request. The worker chooses its next
ActionProposal and a progress/blocked/uncertain/completed report. Different actions
are permitted across decisions without requesting a new goal each tick.

The organization rechecks Pydantic ActionProposal, live delivered objective,
scope, actor-owned sessions and citations and exact mechanical candidate
parameters. Local InspectArtifacts can use an owned ordinary target shell;
remote actions still require the actor's scoped controller. Native admission and
execution are unchanged and remain the final authority. Manual exploration
overrides remain marked interventions, still pass V2 objective scope admission,
and cannot constitute qualification of an autonomous worker. Legacy override
behavior is unchanged.

Every subsequent ordinary worker report includes versioned objective progress,
the originating decision tick and its actual native record. A completion claim
is explicitly **not verified completion**, and does not establish mission success.
The coordinator can issue a new ID or revision after receiving a report. The
latest delivered revision supersedes the old one; an expired replacement never
revives its predecessor. Goals persist across decisions until replacement/expiry.
An empty objective batch leaves existing objectives in place. Versioned cancellation
commands now travel through the same transport, with increasing per-worker
revision and a permanent delivered tombstone until a newer objective arrives.
Worker states distinguish active/progress, blocked, uncertain, completion_claimed,
cancelled and expired. A completion claim pauses new decisions pending coordinator
review; it is never a verified objective or native mission success. Already admitted
pending native work can finish after cancellation; it is not retroactively undone.

## Accounting, storage and interpretation

New prompts are `worker_objectives_v2.txt` and `coordinator_objectives_v2.txt`;
the existing provider's complete/validation/correction path handles them with
role labels `worker_objectives_v2`/`coordinator_objectives_v2`. All calls, repairs,
known tokens and unknown reservations count in the existing shared team budget.
No scripted objective planner substitutes for LLM decisions: the scripted
coordinator fallback is empty, and a scripted worker only reports uncertainty
and waits. A comparable programmed V2 baseline remains future qualification work.

Saved config carries the mode; metadata/manifest carry
`hierarchy_objective_delegation_v2`, `experimental=true` and
`eligible_for_scientific_comparison=false`. Frames save issued objectives,
delivered envelopes, worker claims and outcomes. Original assignment/claim metric
definitions are unchanged; `frame.delegation` separately counts objective envelopes.
Do not interpret an old `delivered_assignments=0` as absent V2 coordination.
Condition hashes include the new mode, and evaluation admission disallows V2;
never pool it with V1 or relabel historical runs. Save machinery is unchanged,
but Run.restore_checkpoint explicitly blocks V2 before any native state read/start.
Legacy restore still delegates unchanged. Pause/continue on the same in-memory
run is different from checkpoint restoration; stopped/saved V2 runs cannot be
restored by this increment. Pickle serialization is not native resume qualification.

## Public deterministic verification

From this development checkout, using an existing Python 3.12+ project environment:

```powershell
python -B -m pytest tests/research/test_hierarchy_v2.py tests/research/test_hierarchy_v2_lifecycle.py -q -p no:cacheprovider
python -B -m pytest tests/test_provider_accounting.py tests/test_parallel_cognition.py tests/test_contracts_and_transport.py tests/research/test_hierarchy_admission.py tests/test_organization_qualification.py tests/research/test_delivery_boundary.py tests/test_evidence_and_gate_metrics.py tests/test_working_context.py tests/test_context.py -m "not engine" -q -rs -p no:cacheprovider
npm run typecheck --prefix frontend
node --experimental-strip-types --test frontend/tests/research-ui.test.mjs frontend/tests/overview.test.mjs
```

The six-tick test uses real Run.advance/Cognition/MessageBus/organization gates,
mocked HTTP and an explicitly simulated native boundary. The original increment
made 5 coordinator and 4 worker requests (162 mock tokens). The refined same
trajectory makes 3 coordinator and 4 worker requests (126 mock tokens). Another worker
has no objective and makes no model requests. The first worker chooses
InspectArtifacts, then DiscoverRemoteSystems under one goal, reports a blocker,
then receives a revised goal before choosing Probe. These are **test fixtures**,
not model reasoning or CybORG success evidence. Tests prohibit real EngineBridge
start/call and unmocked HTTP.

Before any separate live or scientific use: review construct validity, scope
expressiveness and goal lifetime, qualify model comprehension/adversarial cases,
native execution and checkpoint resume, define competent baselines, budget
coordinator/report costs fairly, and approve a distinct scientific protocol.
This increment authorizes none of those executions.

## Verification receipt — 2026-12-07

Original-increment Python regressions: **136 passed, 0 failed, 0 skipped,
8 engine cases deselected**, including 40 V2 cases. Both existing Ollama and
OpenAI transports were exercised with intercepted HTTP only. Frontend: **18 passed**;
typecheck and `git diff --check`: PASS. An initial historical-profile negative
fixture failed before reaching the intended V2 validator; the fixture was corrected
to use a valid historical profile, and the final selection passed. No scoring,
native gate or authorization was relaxed. Native integration/live quality remain
unexecuted and unqualified. The existing provider, old prompts, context code,
transport, policies, RunManager and checkpoint implementation are unchanged;
`runs.py` has only opt-in integration hooks.

Files changed or added (all uncommitted):

```text
backend/app/runs.py
backend/app/hierarchy_v2.py
packages/contracts/models.py
packages/contracts/delegation.py
packages/contracts/schemas/EpisodeConfig.json
packages/contracts/schemas/ExperimentSpec.json
packages/contracts/schemas/DelegatedObjective.json
packages/contracts/schemas/ObjectiveWorkerDecision.json
packages/contracts/schemas/ObjectiveCancellation.json
frontend/src/generated/EpisodeConfig.ts
frontend/src/generated/ExperimentSpec.ts
tools/generate_contracts.py
prompts/coordinator_objectives_v2.txt
prompts/worker_objectives_v2.txt
tests/research/test_hierarchy_v2.py
tests/research/test_hierarchy_v2_lifecycle.py
docs/research/HIERARCHY_V2_DELEGATION_V1.md
```

Branch: `feature/hierarchy-v2-objectives`, local only; its pushRemote is `fork`
(`Yazeedfaris/AbstractCyberSim`). No commit/push/PR/merge was performed. Original
worktrees and historical evidence were preserved. This is GO for code review of
the deterministic prototype, not authorization or qualification for live/scientific
execution.

## مراجعة دورة الحياة والكفاءة — 2026-12-07

هذه إضافة محلية على العمل السابق وليست إعادة بناء أو تأهيلًا علميًا.
حُفظت الملفات المحلية الخمسة عشر قبل التعديل في
`.local/hierarchy-v2/refinement-baseline/`. لم تُعد كتابة الأدلة السابقة.

ما كان موجودًا: هدف ذو نطاق وأدلة ومدة، نقل مؤخر، استمرار عبر عدة قرارات، حرية
اختيار داخل المرشحين الميكانيكيين، تقارير وعوائق، revisions، ومحاسبة مشتركة.
النواقص المثبتة: غياب الإلغاء والحالات الصريحة، إعادة طلب المنسق من cache بلا
حدث جديد، قبول تقرير قديم فوق الأحدث، وعدم وجود حظر برمجي للاستعادة غير المؤهلة.
اختبار إضافي أثبت حجب مرجع عنوان peer حتى بعد قبوله فعلًا من native؛ صُحح في V2
بقبول IDs الموجودة في accepted_peer_evidence فقط، وليس IDs المكتوبة في inbox.
بوابات المصدر والمشاهدة والتسليم والملكية والنطاق بقيت مطلوبة.

الدورة الحالية: إصدار → تسليم → active/progress أو blocked/uncertain → مراجعة
المنسق عند حدث → استبدال revision أو cancellation مسلّم أو expiry.
completion_claimed حالة انتظار مراجعة، لا completed_verified؛ لا يوجد اختبار آلي
يحوّل معيار إنجاز نصيًا إلى نجاح مهمة native. فشل Action لا يثبت استحالة الهدف؛
يمكن للعامل تجربة إجراء بديل مسموح أو الإبلاغ عن العائق. الإلغاء لا يوقف فعلًا
native سبق قبوله، ولا يصطنع نتيجة له.

حالة العامل خاصة؛ حالة المنسق تتغير فقط بتقارير مسلّمة أو بأوامره ومهل أهدافه.
التقارير القديمة وإعادة الإرسال لا تعيدان الحالة للوراء ولا تجددان وقت المشاهدة.
تغيير revision يتطلب زيادة عن آخر هدف أو إلغاء. Tombstone يمنع إحياء هدف قديم
حتى عند إعادة عرض رسالة قديمة. الاستعادة من checkpoint محجوبة، والإيقاف لا
يعني إكمال الهدف أو نجاح المهمة.

تصل التقارير كل tick عبر MessageBus كما كانت. تتطلب مراجعة المنسق معلومات أو
مرشحين مؤهلين جددًا، تغير جلسة/دليل/حالة، نتيجة فعل native، تقرير تقدم أو عائق
جديدًا، غياب إقرار بعد إمكان التسليم، أو انتهاء هدف. توجد مراجعة دورية محدودة
كل 5 ticks منذ آخر مراجعة فعلية. زيادة age أو receipt/decision clock وحدها ليست
معلومة جديدة؛ stale وتوقيت المشاهدة/الاستلام الأصليان يبقيان محفوظين في الطلب.
هذه سياسة schedule تنظيمية V2، لا ضغط للسياق أو تغيير لـContext Engineering.

في fixture الست ticks: استدعاء tick 2 للإسناد الأول؛ tick 4 لتقرير/نتيجة جديدة؛
tick 5 للعائق. لا حدث جديد عند 3 أو 6، لذلك حُذفت مكالمتاهما. بقيت قرارات العامل
الأربعة نفسها. اختُبرت أيضًا سلسلة Discovery ثم Inspection بدل الترتيب المعاكس
تحت نفس الهدف، وإلغاء مسلّم يجعل العامل ينتظر دون مكالمة توليد جديدة.
الحساب الوهمي: 9→7 طلبات و162→126 رمزًا؛ ليست قياسات نموذج حقيقي أو دليل تفوق.

نتيجة الجولة النهائية: **161 passed، 0 failed/errors/skipped، 8 engine deselected**؛
منها **65 حالة V2**، و18 اختبار واجهة مع typecheck ناجح. لا Native: preflight هذا
الـcheckout رفض مسار Python CC4 لعدم توفره، ولم يُغيّر الإعداد أو يُشغّل المحرك.
النتائج الحتمية لا تؤهل فهم النموذج أو تحقيق الأهداف أو جودة سياسة التخطيط.

تغير في هذه الجولة فقط: hierarchy_v2.py، runs.py، delegation.py، promptا V2،
generate_contracts.py، اختبار V2 الأصلي، هذا المستند؛ وأضيف schema الإلغاء واختبار
دورة الحياة. بقيت ملفات العقود والأنواع الأخرى من الإضافة السابقة محفوظة.
Cloud adapter، provider، checkpoint implementation، MessageBus، سياسات Hierarchy
القديم وSwarm، prompts القديمة، المقاييس وشرط نجاح المهمة لم تتغير.

GO لمراجعة الإصدار المحلي واختباراته الحتمية فقط. التأهيل الحقيقي يحتاج بيئة
native مؤهلة، اختبار استعادة مستقل قبل رفع الحظر، وفهم نموذج فعلي للأهداف مع
ضوابط موارد وبروتوكول بحث منفصل ومأذون. لا baseline مبرمج V2 مؤهل حاليًا.
لا commit أو push أو merge أو تعديل PR #3 أو تشغيل علمي.

## Native integration gate and review handoff — 2026-12-07

This section supersedes the earlier native-unexecuted status above; those
receipts describe earlier stages and remain historical. The bounded test
`tests/research/test_hierarchy_v2_native.py` uses real pinned CC4 and intercepted
HTTP cognition only. One goal was issued at tick 2 and delivered before the
worker chose InspectArtifacts at tick 3 (completed TRUE at tick 4), then
DiscoverRemoteSystems (completed TRUE at tick 5). The same objective ID and
revision persisted. A progress report created at tick 5 reached Coordinator at
tick 6, with a saved subsequent private observation. The engine child was reaped.
Mock calls and tokens are test accounting, not real-model usage.

To reproduce, configure process-local `CYBORG_CC4_PYTHON` and
`CYBORG_CC4_CHECKOUT` to an existing qualified CC4 environment; no installation
or model service is required. The pinned checkout is
`8c3c50ca54b176c2de199847944e8dcc035497e3`, Python 3.12, gym 0.26.2 and
numpy 1.26.4. Then run from the repository root:

```powershell
python -B -m pytest tests/research/test_hierarchy_v2_native.py -m engine -q -rs -p no:cacheprovider
```

The test bounds its V2 episode to 12 ticks, 90 seconds of initialization/execution
and 24 intercepted requests. Cleanup uses the existing Run.stop path. Normal
Run.initialize also invokes a separate privileged feasibility helper, bounded
to 12 ticks by this configuration. That helper ended unverified at its horizon;
no historical witness is regenerated. V2 native integration passed, while
separate feasibility qualification and native mission completion remain unproven.
This is a software integration check, not a scientific performance comparison.

The review increment includes this native test alongside the contracts, separate
V2 prompts, opt-in runtime hooks and deterministic regressions listed above.
Full Context, existing providers, Hierarchy V1 and Swarm remain unchanged.
Real-model V2 qualification, competent programmed V2 baseline and checkpoint
resume remain unsupported/unqualified. V2 stays exploration-only and ineligible
for scientific comparison. Private run records and machine-local artifacts are
excluded from publication. The separate Draft PR targets team main; PR #3 is
not part of this review increment.

Publication verification repeated the native gate: **1 passed**. The public
Python regression selection above passed **161 tests, 0 failures/errors/skips,
8 additional engine cases deselected**. Frontend tests: **18 passed**; TypeScript
typecheck and all six checked-in runtime schemas matched. Typecheck used a
byte-identical isolated copy of frontend sources and existing installed
dependencies, without installing packages. Historical evidence was unchanged.
These counts qualify the reviewed software increment, not live-model behavior.
