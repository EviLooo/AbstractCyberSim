"""Offline vocabulary counts and mocked dispatch only; no inference or engine."""
import asyncio
import copy
import hashlib
import json
import os
from pathlib import Path
from contextlib import nullcontext
from types import SimpleNamespace

import httpx
import pytest

from backend.app import providers, token_counting as tc
from backend.app.providers import Cognition, ContextExceeded, ProviderRefusal, project_candidate_input
from packages.contracts.models import ActionProposal, CognitionConfig


def request(view=None, system="system instructions"):
    return {"model": tc.MODEL, "messages": [{"role": "system", "content": system},
        {"role": "user", "content": json.dumps(view or {}, ensure_ascii=False, separators=(",", ":"))}],
        "format": ActionProposal.model_json_schema(), "stream": False, "think": False,
        "truncate": False, "shift": False,
        "options": {"temperature": 0, "num_predict": 512, "num_ctx": 24576}}


def metadata():
    return ({"version": tc.OLLAMA_VERSION}, {"models": [{"name": tc.MODEL, "digest": tc.MODEL_DIGEST}]},
        {"renderer": "qwen3.5", "parser": "qwen3.5", "template_source": "renderer_parser",
         "template": "{{ .Prompt }}", "model_info": {"general.architecture": "qwen35",
            "tokenizer.ggml.model": "gpt2", "tokenizer.ggml.pre": "qwen35",
            "tokenizer.ggml.add_bos_token": False}})


def test_metadata_and_exact_empty_think_renderer():
    tc.validate_metadata(*metadata())
    r = request()
    r["messages"][0]["content"] = "\u2000A\x1c\u3000"
    r["messages"][1]["content"] = " \r\nB\n"
    assert tc.render(r) == ("<|im_start|>system\nA\x1c<|im_end|>\n"
        "<|im_start|>user\nB<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n")
    # Schema is constrained decoder grammar; never appended to the input.
    other = copy.deepcopy(r)
    other["format"]["description"] = "schema metadata" * 5000
    assert tc.render(other) == tc.render(r)


@pytest.mark.parametrize("component", ["version", "model", "renderer", "parser", "template_source", "template", "tokenizer"])
def test_unverified_metadata_rejected(component):
    v, t, s = metadata()
    if component == "version":
        v["version"] = "new-unqualified"
    elif component == "model":
        t["models"][0]["digest"] = "wrong"
    elif component == "tokenizer":
        s["model_info"]["tokenizer.ggml.pre"] = "wrong"
    else:
        s[component] = "wrong"
    with pytest.raises(tc.TokenCountingError):
        tc.validate_metadata(v, t, s)


def test_missing_and_wrong_library_are_rejected_before_loading(tmp_path):
    path = tmp_path / "libllama.dll"
    with pytest.raises(tc.TokenCountingError, match="Missing"):
        tc._hash_file(path, tc.DLL_DIGEST, "library")
    path.write_bytes(b"wrong ABI")
    with pytest.raises(tc.TokenCountingError, match="fingerprint"):
        tc._hash_file(path, tc.DLL_DIGEST, "library")


@pytest.mark.parametrize("mode", ["normal", "no-vocab", "bad-count", "no-marker", "load-failure"])
def test_native_abi_uses_only_vocabulary_and_always_frees(monkeypatch, mode):
    calls = []
    callback = None
    def wrap(function):
        # Python callables expose the same argtypes/restype assignment surface.
        return function
    def set_log(value, _):
        nonlocal callback
        callback = value
    def load(path, params):
        assert params.vocab_only is True and params.n_gpu_layers == 0
        calls.append("load_vocab_only")
        if mode == "load-failure":
            return None
        if mode != "no-marker":
            callback(1, b"llama_model_load: vocab only - skipping tensors", None)
        return 1
    def tokenize(vocab, text, length, tokens, capacity, add_special, parse_special):
        assert add_special is True and parse_special is True and length == len(text)
        calls.append("tokenize")
        return -6 if tokens is None else 5 if mode == "bad-count" else 6
    lib = SimpleNamespace(llama_log_set=wrap(set_log),
        llama_model_default_params=wrap(lambda: tc._Params()),
        llama_model_load_from_file=wrap(load), llama_model_free=wrap(lambda _: calls.append("free")),
        llama_model_get_vocab=wrap(lambda _: None if mode == "no-vocab" else 1),
        llama_tokenize=wrap(tokenize))
    monkeypatch.setattr(tc, "verify_assets", lambda: (Path("libllama.dll"), Path("model.gguf")))
    monkeypatch.setattr(os, "add_dll_directory", lambda _: nullcontext())
    monkeypatch.setattr(tc.C, "CDLL", lambda _: lib)
    if mode == "normal":
        assert tc.native_counts([request()])[0]["input_tokens"] == 6
    else:
        with pytest.raises(tc.TokenCountingError):
            tc.native_counts([request()])
    assert calls.count("free") == (0 if mode == "load-failure" else 1)
    assert not any("decode" in name or "context" in name or "sample" in name for name in vars(lib))


@pytest.mark.parametrize("change", ["think", "images", "tools", "assistant", "stream", "model", "context", "output", "shift", "extra"])
def test_unsupported_shapes_cannot_launch_helper(monkeypatch, change):
    r = request()
    if change in ("think", "stream", "shift"):
        r[change] = True
    elif change == "images":
        r["messages"][1]["images"] = ["base64"]
    elif change in ("tools", "extra"):
        r[change] = []
    elif change == "assistant":
        r["messages"].append({"role": "assistant", "content": "prefix"})
    elif change == "model":
        r["model"] = "another-model"
    else:
        r["options"]["num_ctx" if change == "context" else "num_predict"] += 1
    async def forbidden(*args, **kwargs):
        pytest.fail("Unsupported request launched a native helper")
    monkeypatch.setattr(asyncio, "create_subprocess_exec", forbidden)
    with pytest.raises(tc.TokenCountingError):
        asyncio.run(tc.count_requests([r]))


class Helper:
    def __init__(self, mode):
        self.mode = mode
        self.returncode = None
        self.killed = self.reaped = False

    async def communicate(self, payload):
        if self.mode in ("timeout", "cancel"):
            await asyncio.sleep(100)
        self.returncode = 1 if self.mode == "crash" else 0
        requests = json.loads(payload)
        counts = [tc.result(r, 20, tensors_skipped=True) for r in requests]
        if self.mode == "bad-identity":
            counts[0]["dll_sha256"] = "unverified"
        return json.dumps({"error": "Missing vocabulary"} if self.mode == "missing" else {"counts": counts}).encode(), None

    def kill(self):
        self.killed = True

    async def wait(self):
        self.returncode = -1
        self.reaped = True


@pytest.mark.parametrize("mode", ["ok", "crash", "bad-identity", "missing", "timeout", "cancel"])
def test_helper_protocol_and_cleanup(monkeypatch, mode):
    helper = Helper(mode)
    async def spawn(*args, **kwargs):
        assert "--worker" in args and "shell" not in kwargs
        return helper
    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)
    monkeypatch.setattr(tc, "HELPER_TIMEOUT", .02)
    async def run():
        task = asyncio.create_task(tc.count_requests([request()]))
        if mode == "cancel":
            await asyncio.sleep(.005)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        elif mode == "ok":
            assert (await task)[0]["input_tokens"] == 20
        else:
            with pytest.raises(tc.TokenCountingError):
                await task
    asyncio.run(run())
    assert helper.killed == helper.reaped == (mode in ("timeout", "cancel"))


def mock_http(monkeypatch, replies):
    calls = []
    class Client:
        def __init__(self, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            pass
        async def post(self, url, json):
            calls.append(copy.deepcopy(json))
            assert url.endswith("/api/chat")
            return httpx.Response(200, json=replies[len(calls)-1], request=httpx.Request("POST", url))
    monkeypatch.setattr(httpx, "AsyncClient", Client)
    return calls


def config():
    return CognitionConfig(provider="ollama", model=tc.MODEL, ollama_num_ctx=24576,
                           max_context_bytes=128000, max_team_tokens=60000)


@pytest.mark.parametrize("architecture,role", [("independent", "worker"), ("swarm", "worker"),
                                              ("hierarchy", "worker"), ("hierarchy", "coordinator")])
def test_same_counter_on_all_cognition_roles(tmp_path, monkeypatch, architecture, role):
    counted = []
    async def count(requests):
        counted.extend(copy.deepcopy(requests))
        return [tc.result(r, 100, tensors_skipped=True) for r in requests]
    monkeypatch.setattr(providers, "count_requests", count)
    calls = mock_http(monkeypatch, [{"message": {"content": '{"action":"Sleep"}' if role == "worker" else '{}'},
                                    "prompt_eval_count": 100, "eval_count": 7}])
    cognition = Cognition(config(), tmp_path / "records.jsonl")
    view = {"workers": ["Red_0"], "delivered_reports": [], "architecture": architecture}
    asyncio.run(cognition.worker("Red_0", view, {"action": "Sleep"}) if role == "worker" else cognition.coordinator(view, {}))
    assert calls == counted and cognition.used == 107 and cognition.calls == 1
    record = json.loads(cognition.path.read_text())
    assert record["context_policy"]["counter_version"] == tc.VERSION
    assert record["reserved_tokens"] == 1636
    assert record["context_policy"]["request_sha256"] == tc.digest(calls[0])


@pytest.mark.parametrize("issue", ["wrong-assets", "overflow", "bytes", "cancel", "refusal", "unsupported"])
def test_provider_failures_are_safe_and_explicit(tmp_path, monkeypatch, issue):
    seen = []
    async def count(requests):
        seen.extend(requests)
        if issue == "wrong-assets":
            raise tc.TokenCountingError("Wrong library version")
        if issue == "cancel":
            raise asyncio.CancelledError()
        for r in requests:
            tc.render(r)
        return [tc.result(r, 24576 if issue == "overflow" else 100) for r in requests]
    monkeypatch.setattr(providers, "count_requests", count)
    calls = mock_http(monkeypatch, [{"message": {"content": "", "refusal": "declined"},
        "prompt_eval_count": 100, "eval_count": 4}])
    cfg = config()
    if issue == "unsupported":
        cfg.max_output_tokens = 513
    cognition = Cognition(cfg, tmp_path / "blocked.jsonl")
    with pytest.raises(asyncio.CancelledError if issue == "cancel" else ProviderRefusal if issue == "refusal" else ContextExceeded):
        asyncio.run(cognition.worker("Red_0", {"value": "x" * 129000} if issue == "bytes" else {}, {"action": "Sleep"}))
    assert len(calls) == cognition.calls == (1 if issue == "refusal" else 0)
    if issue != "refusal":
        assert cognition.used == 0
    if issue == "bytes":
        assert not seen
    elif issue != "refusal":
        saved = json.loads(cognition.path.read_text())
        assert saved["dispatched"] is False
        if issue != "overflow":
            assert saved["context_policy"]["counter_version"] == tc.VERSION
            assert saved["context_policy"]["verification"] == "failed"


def test_repair_recounted_bounded_and_charged(tmp_path, monkeypatch):
    seen = []
    async def count(requests):
        seen.extend(requests)
        return [tc.result(r, 50) for r in requests]
    monkeypatch.setattr(providers, "count_requests", count)
    calls = mock_http(monkeypatch, [{"message": {"content": content}, "prompt_eval_count": 50, "eval_count": 3}
        for content in ("bad JSON", '{"action":"Sleep"}')])
    cognition = Cognition(config(), tmp_path / "repair.jsonl")
    assert asyncio.run(cognition.worker("Red_0", {}, {"action": "Sleep"}))["action"] == "Sleep"
    assert len(calls) == len(seen) == cognition.calls == 2 and cognition.used == 106
    assert "format_repair" in json.loads(seen[1]["messages"][1]["content"])


HISTORY_SPEC = json.loads((Path(__file__).parent / "fixtures/native_token_history_v1.json").read_text(encoding="utf-8"))


def pinned_json(path, expected):
    data = path.read_bytes()  # Missing local evidence is reported, never regenerated.
    assert hashlib.sha256(data).hexdigest() == expected, f"Historical evidence changed: {path}"
    return json.loads(data)


def historical_corpus(root=tc.ROOT, spec=HISTORY_SPEC):
    """Explicit immutable references; new folders/HEAD/prompts cannot change them."""
    assert spec["version"] == 1
    assert spec["scope"] == {k: getattr(tc, k) for k in spec["scope"]}
    assert spec["schema_sha256"] == tc.digest(ActionProposal.model_json_schema())
    for sha, text in spec["systems"].items():
        assert hashlib.sha256(text.encode()).hexdigest() == sha
    corpus = []
    for run in spec["runs"]:
        relative = Path(".local") / run["kind"] / run["attempt"] / "runs" / run["run_id"]
        assert relative.as_posix() == run["path"] and ".." not in relative.parts
        base = root / relative
        manifest = pinned_json(base / "manifest.json", run["manifest_sha256"])
        if "preflight_sha256" in run:
            preflight = pinned_json(base.parents[1] / "preflight.json", run["preflight_sha256"])
            assert preflight["ollama_version"]["version"] == tc.OLLAMA_VERSION
            assert preflight["model"]["digest"] == tc.MODEL_DIGEST
            assert preflight["model"]["name"] == tc.MODEL
        path = base / "provider-transcripts.jsonl"
        data = path.read_bytes()
        assert hashlib.sha256(data).hexdigest() == run["transcript_sha256"], f"Historical transcript changed: {path}"
        records = [json.loads(line) for line in data.decode("utf-8").splitlines()]
        assert len(records) == len(run["records"])
        for ref in run["records"]:
            row = records[ref["index"]]
            assert (row["role"], row["actor"]) == (ref["role"], ref["actor"])
            assert row.get("response", {}).get("prompt_eval_count") == ref["prompt_eval_count"]
            system = spec["systems"][ref["prompt_sha256"]]
            assert manifest["prompt_hashes"][ref["role"]] == ref["prompt_sha256"]
            if ref["request_source"] == "persisted_wire":
                r = copy.deepcopy(row["request"])
                assert r["messages"][0]["content"] == system
                assert json.loads(r["messages"][1]["content"]) == row["input"]
            else:
                assert ref["request_source"] == "legacy_input_reconstruction" and "request" not in row
                assert row["prompt_hash"] == ref["prompt_sha256"]
                r = request(row["input"], system)
                r["format"] = row["schema"]
            assert row.get("candidate_projection", {}).get("version", "unprojected") == ref["representation"]
            assert tc.digest(r) == ref["request_sha256"]
            tc.render(r)  # Preserve production model/rendering/options eligibility.
            if ref["prompt_eval_count"] is not None:
                assert row["model_requested"] == row["response"]["model"] == tc.MODEL
                assert row["response"]["done"] is True
                assert row.get("think") is False
            corpus.append({"label": f"{run['kind']}/{run['run_id']}/request-{ref['index']}-{ref['role']}",
                "request": r, "actual": ref["prompt_eval_count"], "frame": False,
                "cohort": run["cohort"], "representation": ref["representation"]})
        system = spec["systems"][manifest["prompt_hashes"]["worker"]]
        for ref in run["frames"]:
            frame = pinned_json(base / "frames" / ref["file"], ref["sha256"])
            assert frame["tick"] == ref["tick"] and list(frame["private_views"]) == ref["actors"]
            for actor in ref["actors"]:
                corpus.append({"label": f"{run['kind']}/{run['run_id']}/frame-{ref['tick']}-{actor}",
                    "request": request(frame["private_views"][actor], system), "actual": None,
                    "frame": True, "cohort": run["cohort"], "representation": "saved_private_view"})
    return corpus


def historical_references(spec=HISTORY_SPEC):
    """Collect all 33 cases even on CI without private local evidence."""
    result, offset = [], 0
    for run in spec["runs"]:
        for ref in run["records"]:
            if ref["prompt_eval_count"] is not None:
                result.append((offset + ref["index"], {
                    "label": f"{run['kind']}/{run['run_id']}/request-{ref['index']}-{ref['role']}",
                    "actual": ref["prompt_eval_count"], "cohort": run["cohort"]}))
        offset += len(run["records"]) + sum(len(f["actors"]) for f in run["frames"])
    return result


async def count_batches(requests, counter=None):
    """Test-only batching; production MAX_BATCH and all safety checks stay intact."""
    counter = counter or tc.count_requests
    counts = []
    for start in range(0, len(requests), tc.MAX_BATCH):
        batch = await counter(requests[start:start + tc.MAX_BATCH])
        assert len(batch) == min(tc.MAX_BATCH, len(requests) - start)
        counts.extend(batch)
    return counts


try:
    CORPUS = historical_corpus()
    MISSING_HISTORY = None
except FileNotFoundError as exc:
    CORPUS, MISSING_HISTORY = [], str(exc)
HISTORICAL = historical_references()


def test_reference_manifest_preserves_baseline_and_additional_measurements():
    assert len(HISTORY_SPEC["runs"]) == 8
    assert [sum(r["cohort"] == c for _, r in HISTORICAL)
            for c in ("baseline", "additional")] == [27, 6]
    extra = [r for run in HISTORY_SPEC["runs"] if run["cohort"] == "additional"
             for r in run["records"] if r["prompt_eval_count"] is not None]
    assert [r["prompt_eval_count"] for r in extra] == [2204, 2204, 2204, 2204, 6632, 6621]
    assert all(r["representation"] == "candidate_defaults_v1" for r in extra)
    assert all("preflight_sha256" in r for r in HISTORY_SPEC["runs"] if r["cohort"] == "additional")


def materialized_reference(root, projected=False):
    """Synthetic files for loader tests, NEVER historical count evidence."""
    system = "public synthetic instructions"
    sha = hashlib.sha256(system.encode()).hexdigest()
    view = {"eligible_candidates": [{"action": "Sleep", "session": 0, "rationale": ""}]}
    if projected:
        view = project_candidate_input(view)[0]
    r = request(view, system)
    row = {"role": "worker", "actor": "Red_0", "input": view, "request": r,
           "model_requested": tc.MODEL, "think": False,
           "response": {"model": tc.MODEL, "done": True, "prompt_eval_count": 17}}
    if projected:
        row["candidate_projection"] = {"version": "candidate_defaults_v1"}
    spec = copy.deepcopy(HISTORY_SPEC)
    spec["systems"] = {sha: system}
    run = {"kind": "swarm-llm-pilot", "attempt": "synthetic", "run_id": "fixture",
           "path": ".local/swarm-llm-pilot/synthetic/runs/fixture", "cohort": "baseline"}
    base = root / run["path"]
    (base / "frames").mkdir(parents=True)
    contents = {
        "manifest.json": {"prompt_hashes": {"worker": sha}},
        "provider-transcripts.jsonl": row,
        "frames/000000.json": {"tick": 0, "private_views": {"Red_0": view}},
    }
    hashes = {}
    for file, content in contents.items():
        data = (json.dumps(content) + "\n").encode()
        (base / file).write_bytes(data)
        hashes[file] = hashlib.sha256(data).hexdigest()
    run.update(manifest_sha256=hashes["manifest.json"],
        transcript_sha256=hashes["provider-transcripts.jsonl"],
        records=[{"index": 0, "role": "worker", "actor": "Red_0", "prompt_eval_count": 17,
                  "prompt_sha256": sha, "request_sha256": tc.digest(r),
                  "representation": "candidate_defaults_v1" if projected else "unprojected",
                  "request_source": "persisted_wire"}],
        frames=[{"file": "000000.json", "tick": 0, "actors": ["Red_0"],
                 "sha256": hashes["frames/000000.json"]}])
    spec["runs"] = [run]
    return spec, base


@pytest.mark.parametrize("projected", [False, True])
def test_explicit_corpus_ignores_discovery_order_and_preserves_wire(tmp_path, monkeypatch, projected):
    spec, base = materialized_reference(tmp_path, projected)
    # An earlier-sorting unrelated run must never enter the corpus.
    unrelated = tmp_path / ".local/swarm-llm-pilot/000-first/runs/other"
    unrelated.mkdir(parents=True)
    (unrelated / "provider-transcripts.jsonl").write_text("not even JSON")
    monkeypatch.setattr(Path, "glob", lambda *a, **k: pytest.fail("Directory discovery used"))
    monkeypatch.setattr(Path, "rglob", lambda *a, **k: pytest.fail("Directory discovery used"))
    corpus = historical_corpus(tmp_path, spec)
    assert len(corpus) == 2 and corpus[0]["actual"] == 17
    wire = json.loads((base / "provider-transcripts.jsonl").read_text())["request"]
    assert corpus[0]["request"] == wire
    assert corpus[0]["representation"] == ("candidate_defaults_v1" if projected else "unprojected")
    assert historical_references(spec)[0][1]["label"] == corpus[0]["label"]


@pytest.mark.parametrize("file", ["manifest.json", "provider-transcripts.jsonl", "frames/000000.json"])
def test_changed_historical_files_fail_instead_of_updating_expectations(tmp_path, file):
    spec, base = materialized_reference(tmp_path)
    with (base / file).open("ab") as stream:
        stream.write(b" ")
    with pytest.raises(AssertionError, match="changed"):
        historical_corpus(tmp_path, spec)


def test_missing_reference_and_scope_drift_are_explicit(tmp_path):
    spec, base = materialized_reference(tmp_path)
    invalid = copy.deepcopy(spec)
    invalid["scope"]["MODEL_DIGEST"] = "another-model"
    with pytest.raises(AssertionError):
        historical_corpus(tmp_path, invalid)
    (base / "provider-transcripts.jsonl").unlink()
    with pytest.raises(FileNotFoundError):
        historical_corpus(tmp_path, spec)
    # Reference collection is stable even without local artifacts.
    assert len(historical_references(spec)) == 1


def test_historical_batches_respect_helper_limit_and_keep_order():
    seen = []
    async def counter(batch):
        assert 1 <= len(batch) <= tc.MAX_BATCH == 128
        seen.append(len(batch))
        return batch
    requests = list(range(164))
    assert asyncio.run(count_batches(requests, counter)) == requests
    assert seen == [128, 36]


@pytest.fixture(scope="module")
def measured():
    # Optional local assets; CI must not download them or impersonate native counts.
    if os.name != "nt" or not (Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Ollama/lib/ollama/libllama.dll").is_file():
        pytest.skip("Qualified local Ollama assets unavailable; no download permitted")
    if MISSING_HISTORY:
        pytest.skip("Pinned historical evidence missing; see fixtures/NATIVE_TOKEN_HISTORY.md: " + MISSING_HISTORY)
    projected = []
    for row in CORPUS:
        r = copy.deepcopy(row["request"])
        view = json.loads(r["messages"][1]["content"])
        r["messages"][1]["content"] = json.dumps(project_candidate_input(view)[0], ensure_ascii=False, separators=(",", ":"))
        projected.append(r)
    repair = copy.deepcopy(projected[0])
    view = json.loads(repair["messages"][1]["content"])
    view["format_repair"] = {"instruction": "Return valid JSON using original private context."}
    repair["messages"][1]["content"] = json.dumps(view, ensure_ascii=False, separators=(",", ":"))
    counts = asyncio.run(count_batches([r["request"] for r in CORPUS] + projected + [projected[0], repair]))
    return counts[:len(CORPUS)], counts[len(CORPUS):2*len(CORPUS)], counts[-2:]


@pytest.mark.parametrize("index,row", HISTORICAL, ids=[row["label"] for _, row in HISTORICAL])
def test_exact_historical_prompt_count(measured, index, row):
    original, projected, _ = measured
    assert original[index]["input_tokens"] == row["actual"]
    assert original[index]["tensors_skipped"] is True


def test_all_saved_contexts_and_rejected_swarm_prediction(measured):
    original, projected, _ = measured
    baseline = [i for i, r in enumerate(CORPUS) if r["cohort"] == "baseline"]
    assert len(baseline) == 63
    assert sum(r["cohort"] == "baseline" for _, r in HISTORICAL) == 27
    assert len(CORPUS) == 81 and len(HISTORICAL) == 33
    assert all(r["required_tokens"] <= 24576 for r in projected)
    blocked = [r["label"] for r in CORPUS].index(HISTORY_SPEC["blocked_label"])
    assert original[blocked]["input_tokens"] == 6985
    assert projected[blocked]["input_tokens"] == 6623
    assert projected[blocked]["required_tokens"] == 8159
    assert 24576 - projected[blocked]["required_tokens"] == 16417
    workers = [projected[i]["input_tokens"] for i in baseline if not CORPUS[i]["frame"] and CORPUS[i]["label"].endswith("worker")]
    coordinators = [projected[i]["input_tokens"] for i in baseline if CORPUS[i]["label"].endswith("coordinator")]
    frames = [projected[i]["input_tokens"] for i in baseline if CORPUS[i]["frame"]]
    assert (max(workers), max(coordinators), max(frames)) == (6623, 3125, 9119)
    print(json.dumps({"contexts": len(CORPUS), "historical_exact_matches": len(HISTORICAL),
        "max_worker": max(workers), "max_coordinator": max(coordinators), "max_frame_lower_bound": max(frames),
        "offline_batch_seconds": original[0]["initialization_and_batch_seconds"]}))


def test_native_repair_input_is_recounted_without_erasing_context(measured):
    _, _, (base, repair) = measured
    assert repair["input_tokens"] > base["input_tokens"]
    assert repair["request_sha256"] != base["request_sha256"]
    assert repair["required_tokens"] == repair["input_tokens"] + 512 + 1024


def test_rejected_swarm_now_passes_real_counter_before_mocked_http(tmp_path, monkeypatch, measured):
    row = CORPUS[[r["label"] for r in CORPUS].index(HISTORY_SPEC["blocked_label"])]
    view = json.loads(row["request"]["messages"][1]["content"])
    original = copy.deepcopy(view)
    calls = mock_http(monkeypatch, [{"message": {"content": '{"action":"Sleep"}'},
                                  "prompt_eval_count": 6623, "eval_count": 7}])
    cognition = Cognition(config(), tmp_path / "offline-prediction-mocked-response.jsonl")
    assert asyncio.run(cognition.complete("worker", "Red_0", view, row["request"]["format"], {})) == {"action": "Sleep"}
    saved = json.loads(cognition.path.read_text())
    assert saved["context_policy"]["input_tokens"] == 6623
    assert saved["context_policy"]["required_tokens"] == 8159
    assert saved["context_policy"]["request_sha256"] == tc.digest(calls[0])
    assert saved["dispatched"] is True and view == original
    # Only a mocked HTTP response above; not evidence of any new Qwen decision.
