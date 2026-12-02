# تسليم Student 2 — دليل الاختبار والمراجعة

هذا تسليم هندسي للمراجعة، وليس بروتوكول دراسة نهائية أو تصريحًا بتشغيل تجارب.
المرجع: [الخطة المعتمدة](REVISED_GRADUATION_PLAN.md). المعالجة الأساسية هي
**Qwen with Organizational Guidance**؛ لم تُحذف `suggested_action` ولم تتغير
قواعد القبول أو تعريفات المقاييس التسعة. التشخيصات الجديدة مستقلة ومحددة الإصدار.

## 1. الاختبارات العادية: ابدأ هنا

نفّذ الأوامر من جذر المستودع. الأوامر التالية مكتوبة لـWindows/PowerShell؛
في الأنظمة الأخرى استبدل مسار المفسّر بمفسّر البيئة المحلية المناسب.
بيئة الخدمة تحتاج Python 3.12+، وهي منفصلة عن بيئة المحرك.
لجهاز جديد فقط، وبعد اختيار المفسّر المناسب:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.[dev]'
npm ci --prefix frontend
```

لا تعِد إنشاء بيئة موجودة أو تغيير ملفات القفل. حزمة `analysis` اختيارية للرسم،
وليست مطلوبة لمجموعة المراجعة المحدودة التالية:

```powershell
.\.venv\Scripts\python.exe -B -m pytest tests/test_contracts_and_transport.py tests/test_provider_accounting.py tests/research/test_candidate_projection.py tests/research/test_citation_diagnostics.py tests/research/test_evidence_citation_contract.py tests/research/test_evaluation_controls.py tests/research/test_batch_supervision.py tests/research/test_development_calibration.py -m 'not engine' -q -rs -p no:cacheprovider
npm run typecheck --prefix frontend
node --experimental-strip-types --test frontend/tests/research-ui.test.mjs frontend/tests/overview.test.mjs
```

أمر Node اختُبر على Node 24؛ استخدم إصدارًا يدعم تشغيل TypeScript بهذه الطريقة.
لا يوجد `npm test` معرف في المشروع. اختبارات Python أعلاه تستخدم ردودًا وهمية؛
بعض اختبارات Windows تشغّل أبناء خاملة للتحقق من Job Object، وليس CybORG أو Qwen.
اختبار العقود يقارن JSON مع نماذج Python. لإعادة التوليد عند تعديل عقد معتمد فقط:

```powershell
.\.venv\Scripts\python.exe -B tools/generate_contracts.py
npm run contracts --prefix frontend
git diff -- packages/contracts/schemas frontend/src/generated
```

إعادة التوليد تكتب الملفات؛ ليست خطوة مطلوبة للفحص العادي. يجب مراجعة Python
وJSON وTypeScript معًا. ملفا الأنواع الحاليان طابقا التوليد في الذاكرة دون كتابة.

### الأدلة الخاصة والاختبارات الاختيارية

لا تُنشر `.local` أو الأوزان أو سجلات المطالبات أو بيئات Python أو DLLs المحلية.
اختبارات بعض الاستشهادات/العوالم/المعايرة تستخدم أدلة تاريخية اختيارية؛ عند غيابها
سيظهر `skip` صريح. اختبارات Windows تتخطى الأجزاء الخاصة بالمنصة خارج Windows.
وجود ملف خاص بهوية أو checksum خاطئة يجب أن يفشل، وليس أن يُعامل كدليل سليم.
لا تنسخ بيانات witness المميزة إلى prompts أو fixtures عامة لحل skip.

في تحقق التسليم المحلي: **470 passed، 0 failed، 80 deselected** لمجموعة Python
الموسعة المحدودة، و**18/18** للواجهة، ونجح typecheck. تشمل الاستبعادات اختبارات
المحرك، والتحقق الفعلي الإضافي من tokenizer المحلي، واختبار الرسم الذي يحتاج
`matplotlib` غير المثبت هنا. هذه ليست نتائج نجاح لتلك الاختبارات المستبعدة.
محاكاة غياب الأدلة الاختيارية أعطت **24 skipped** كما هو مقصود.
مطابقة 33/33 token counts تاريخية أُثبتت سابقًا، ولم تُعَد في هذا التسليم.

## 2. اختبارات Native CC4: منفصلة عن المجموعة السابقة

تحتاج Python 3.12 مستقلًا وcheckout مثبتًا على:
`8c3c50ca54b176c2de199847944e8dcc035497e3`، مع قفل
`engine/cc4.requirements.lock`. في Windows، وبعد مراجعة متطلبات الجهاز:

```powershell
./tools/setup_cc4.ps1 -Python 'C:\path\to\Python312\python.exe'
.\.venv\Scripts\python.exe -B -m pytest tests/research/test_interfaces.py tests/test_organization_qualification.py -m engine -q -p no:cacheprovider
```

استبدل مسار Python بمسار حقيقي؛ السكربت يرفض checkout مختلفًا أو معدلًا.
المسار الافتراضي للمفسّر هو `.engine/cc4/venv/Scripts/python.exe`؛ يمكن استخدام
`CYBORG_CC4_PYTHON` و`CYBORG_CC4_CHECKOUT` لجلسة ذات إعداد مؤهل آخر.
هذه اختبارات تكامل برمجية بخطوات native محدودة، وليست مقارنة علمية أو استدعاء LLM.
لم تُشغّل في تسليم اليوم. سابقًا نجح 29 اختبار CC4؛ اختبارات legacy التسعة لم
تُنفذ لغياب Python 3.8، ولا يغطيها إعداد CC4.

## 3. التأهيل الحقيقي الاختياري لـQwen: يحتاج إذنًا مستقلًا

Independent وHierarchy وSwarm اجتازت تأهيلًا تقنيًا محليًا سابقًا، لا إثباتًا
لنجاح المهمة أو جودة التخطيط أو التفوق العلمي. لا يلزم تكرارها لمراجعة الكود.
يمكن عرض إعدادات الأدوات دون تشغيل:

```powershell
.\.venv\Scripts\python.exe -B tools/run_bounded_llm_e2e.py
.\.venv\Scripts\python.exe -B tools/run_hierarchy_llm_pilot.py
.\.venv\Scripts\python.exe -B tools/run_swarm_llm_pilot.py
```

دون `--execute --allow-local-model` تبقى هذه أوامر preview. إذا أُجيز لاحقًا
اختبار Swarm واحد على البيئة المؤهلة، فهذا هو مدخله الحالي:

```powershell
.\.venv\Scripts\python.exe -B tools/run_swarm_llm_pilot.py --execute --allow-local-model --keep-awake
```

هذا الأمر **يشغّل استدلالًا ومحركًا حقيقيين** ولا يُنفذ ضمن المراجعة العادية.
يلزم RAM متاحة 5 GiB ومساحة 2 GiB على الأقل، Ollama 0.40.16 وqwen3.5:4b
ببصمته المثبتة، GGUF/renderer/libllama مؤهلة، CC4 سليم، وعدم وجود تجربة منافسة.
عداد tokens مربوط حاليًا ببيئة Windows AMD64 وأصول محلية مثبتة؛ لا يكفي تطابق اسم
النموذج على جهاز مختلف. لا تنزيل أو تبديل تلقائي. keep-awake مؤقت واختياري،
ويجب تحريره عند الخروج. نافذة 900 ثانية best-effort، وليست ضمان نظام real-time؛
خدمة Ollama الخارجية خارج Job Object، وإثبات توقف حسابها بعد قطع العميل محدود.

## 4. Development calibration: معاينة أولًا، وظيفة واحدة لكل إذن

راجع [العقد التطويري](DEVELOPMENT_CALIBRATION_V1.md). يدعم فقط العالم المؤهل
`dev-investigate-2`، development، seed 100، عاملين. الـwitness الخاص وبصمات
المصدر إلزامية؛ لن يعمل الأمر على clone جديد بلا تلك الأدلة المطابقة.

```powershell
.\.venv\Scripts\python.exe -B -m backend.app.cli calibration-preview
```

المعاينة لا تولّد عالمًا ولا تشغّل episode. إعداد binding/queue محلي خاص، عند
الحاجة وبعد المراجعة، لا ينفذ وظيفة أيضًا:

```powershell
.\.venv\Scripts\python.exe -B -m backend.app.cli calibration-create --data-root .local/development-calibration
```

الترتيب المقترح أربع وظائف: baseline Hierarchy ثم baseline Swarm، ثم guided-Qwen
Hierarchy ثم guided-Qwen Swarm. لا يُصرح بالأربع دفعة واحدة. بعد إذن بشري منفصل
للوظيفة التالية، استخدم معرفات المعاينة الفعلية، دون إنشاء queue جديدة لإعادة فشل:

```powershell
.\.venv\Scripts\python.exe -B -m backend.app.cli batch-run BATCH_ID --data-root .local/development-calibration --execute --max-jobs 1 --technical-retries 0 --authorize-job JOB_ID --authorization-reference REVIEW_REFERENCE
```

القيم الكبيرة placeholders، تُستبدل بالقيم الحقيقية؛ REVIEW_REFERENCE مرجع إذن
بشري وليس كلمة مرور. أضف `--allow-live` فقط لوظيفة Qwen المأذون بها. baseline
scripted معلن ولا يحتاج Ollama. أي تغير مصدر/اعتماد يُبطل binding القديم.
لا يوجد تصريح تشغيل في هذا الدليل، ولم تُنفّذ أي معايرة حتى التسليم.
النتائج تُوسم DEVELOPMENT ولا يجوز ترقيتها إلى held-out/final study.

## 5. التقييم العلمي النهائي: غير جاهز للتنفيذ

بوابة Study الأصلية ما زالت تتطلب splits حقيقية وشواهد native وبصمات مجمدة
ومراجعة pairing والموارد والاستبعادات. لا تنشئ validation/test وهميين.
الـ14 cells في المسودة ليست عينة معتمدة؛ held-out linear به collision سببي
مؤكد، ولا يكفي تغيير seed أو عنوان شبكة لإصلاح الفصل. العالم التطويري الواحد
صالح لتشخيص التكلفة والواجهات لكنه لا يثبت ضرورة التواصل أو تحقيق H1/H2.

راجع [مذكرة المعالجة](COGNITION_RESEARCH_NOTE_V1.md)،
[مسودة التقييم](COGNITION_EVALUATION_DRAFT_V1.md)، و[بوابة Phase 2](PHASE2_FINAL_GATE_V1.md).
تشخيص relevance بنيوي/حتمي خارج الإنترنت، ولا يثبت صحة rationale أو التأثير السببي
للرسالة على القرار. المقاييس التاريخية محفوظة. زمن CPU والموارد، إلغاء Ollama
الخارجي، صلاحية splits، والقرارات البشرية حول العينة تبقى قيودًا معلنة.

## مراجعة عمر والفريق

راجعوا خصوصًا `batches` و`studies` و`runs` وhook الحجوزات قبل HTTP في `providers`،
وعقد shared evidence، والعقود المولدة في Python/JSON/TypeScript ضمن التغييرات
السابقة. ضوابط الموارد وعزل الباحث يجب أن تبقى متسقة عبر المعماريات. لا دمج تلقائي
ولا تغيير للـprompts أو الآليات بهدف إنجاح النتائج. أول خطوة آمنة هي اختبارات
القسم الأول ومراجعة Draft PR؛ قرار تنفيذ baseline تطويري واحد يأتي لاحقًا.
