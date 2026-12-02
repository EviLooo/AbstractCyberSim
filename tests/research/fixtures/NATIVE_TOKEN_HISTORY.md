# Pinned offline tokenizer references (v1)

`native_token_history_v1.json` is a reference index, not a private observation
bundle. It contains the four public system-prompt variants, immutable file and
request hashes, exact transcript record indices, frame identities, and observed
Ollama `response.prompt_eval_count` values. Expected counts came from the saved
responses, not the counter being tested. Do not regenerate this index to repair
a failing comparison.

## Frozen selection

Paths are relative to the repository: `.local/<kind>/<attempt>/runs/<run_id>/`.
The index lists every selected transcript record and frame/actor explicitly;
new folders and changes to Git HEAD or current prompts do not change selection.

| Cohort | Kind | Attempt | Run ID | Contexts | Observed counts |
| --- | --- | --- | --- | ---: | ---: |
| Original | llm-e2e-acceptance | 5b4ae02163c5422db38e0dab118cf4b0 | bbc37fd3589842908f16f2dce7fa6d25 | 4 | 1 |
| Original | llm-e2e-acceptance | a4e49c2d89b444d59a5824a0a34390a9 | dc759c003bcd45d6b8b52bdde45fe88e | 2 | 0 |
| Original | hierarchy-llm-pilot | 4d97822a6ca04f25af22a7994120be98 | c4ce70b9009746bd8497fd201ae9f702 | 19 | 9 |
| Original | hierarchy-llm-pilot | a2e5106b31954216a02d23fa3aec6575 | c2a3aa41f93c47f6af57795aca5ec7d5 | 18 | 9 |
| Original | hierarchy-llm-pilot | cc3ba3ac1dc644428c0766fbdc01c5e0 | 82dc2f8e2d5b4b4e8fc80a1d86a78753 | 13 | 6 |
| Original | swarm-llm-pilot | b299fbd629b146ffbfd76586b93d5849 | 750695a662144351a70b92e69b947eb0 | 7 | 2 |
| Additional | swarm-llm-pilot | 834e641edea64be38b979ef00c7e4d25 | fc06f9963d174d94ad89c8102167ae6d | 7 | 2 |
| Additional | swarm-llm-pilot | 703748a392b64db1846699a38a8edd5e | b4cccfa7857d4a0d997b5e94ebe3505a | 11 | 4 |

Original coverage is still 63 contexts and 27 observed counts. The six
additional observations are 2204, 2204 (run fc06, records 0/1) and 2204, 2204,
6632, 6621 (run b4cc, records 0/1/2/3). Each has a separate exact-match test.
These six records preserve their actual projected wire requests and have pinned
preflight Ollama 0.40.16/model-digest evidence. A timeout without a saved response
never becomes an expected count.

Original requests are labelled `unprojected`; later wire requests are labelled
`candidate_defaults_v1`. Frame views have no observed token count. Projected
variants and a synthetic repair are counter experiments, not independently
observed measurements. The original blocked request is fixed to run 750695a6,
record 2; its established 6985 -> 6623 regression is retained.

Older records lacking a full wire request are reconstructed only from their
frozen input, schema and public prompt. Their count-only request uses the pinned
renderer profile; missing historical HTTP options/version/digest are not claimed
to have been recorded. The original 27-match baseline is retained as historical
tokenization evidence, not retroactive proof of every old runtime fingerprint.
Production model/renderer/version/GGUF/DLL eligibility checks remain unchanged.

## Team reproduction without committing evidence

1. Review/commit the test, this index and this guide together with their existing
   provider/counter dependencies. Never force-add `.local`, model files or DLLs.
2. Obtain an authorized read-only copy of the eight exact run directories above.
   Restore them under the same ignored `.local` paths. Copy the three indexed
   Swarm `preflight.json` files at their attempt roots as well. The loader checks
   hashes before using any record and rejects altered files/counts/requests.
3. Provide the already-qualified Windows AMD64 Ollama 0.40.16 installation,
   qwen3.5:4b model and libllama fingerprints listed in the index/production
   counter. Set `OLLAMA_MODELS` only for the invoking process if the existing
   model directory is not the default. The tests never download or substitute
   assets, start a service, or alter global settings.
4. From the repository root, use its existing virtual environment:

   ```powershell
   .\.venv\Scripts\python.exe -B -m pytest tests/research/test_native_token_counting.py -v -p no:cacheprovider
   ```

The real counter loads vocabulary only (`tensors_skipped=true`), never performs
generation, and reads only `/api/version`, `/api/tags`, `/api/show` metadata.
There is no real `/api/chat` dispatch: the provider-path test mocks chat HTTP.
164 requests (81 originals + 81 projections + base/repair) are counted in
128/36 batches. Each batch retains the existing
128-request, payload, helper-time and fingerprint restrictions.

On machines without the private evidence or local DLL, historical cases report
explicit skips with this guide; they remain collected instead of disappearing.
Wrong fingerprints, changed evidence, incompatible requests and a running but
incompatible/unreachable metadata service fail explicitly, rather than passing
with fake counts. A qualification report must state these skips and cannot claim
historical coverage on that machine. Portable synthetic/mocked tests still run.
