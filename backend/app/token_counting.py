"""Pinned, text-only Ollama 0.40.16/Qwen3.5 token counting, never inference.

Renderer: ollama v0.40.16 model/renderers/{renderer,qwen35}.go.
ABI: llama.cpp 6c01da627 include/llama.h, Windows AMD64 only. The DLL hash
is checked BEFORE calling that ABI. A bounded disposable process contains C
failures; it loads vocabulary only, never a context, tensors, or a sampler.
Ollama supplies `format` separately as json_schema, not as prompt text.
"""
import asyncio
import ctypes as C
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

import httpx

VERSION = "qwen35_vocab_v1"
OLLAMA_VERSION = "0.40.16"
MODEL = "qwen3.5:4b"
MODEL_DIGEST = "d8b0f5e9760cd1682034f292d7ef72ec46f432149be0df7574bf2d6e92e38c04"
# Ollama's local manifest additionally records runner/format and origin layers;
# its bytes differ from the upstream distribution digest returned by /api/tags.
MANIFEST_DIGEST = "e0b8c85c75aad2573ff49bec177ebb1013772fba665a53d64c04266439a2222d"
GGUF_DIGEST = "a9d0a3e1d8c91732a3812becd31f8d4a8ff57414903f226306069f0437e2ac50"
DLL_DIGEST = "8831be8f308bfdd5971a56412814a7eebce2dfc4d504b7944e1a676799313c3e"
RENDERER = "ollama_0.40.16_qwen35_empty_think_v1"
SAFETY_TOKENS = 1024
HELPER_TIMEOUT = 30
MAX_BATCH = 128
MAX_PAYLOAD = 16 * 1024 * 1024
ROOT = Path(__file__).resolve().parents[2]


class TokenCountingError(RuntimeError):
    """The validated count is unavailable; dispatch must not proceed."""


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def _trim_go(text):
    # Go unicode.IsSpace (Unicode White_Space), unlike Python's extra U+001C-1F.
    whitespace = "\t\n\v\f\r \u0085\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000"
    return text.strip(whitespace)


def render(request):
    """Only the audited shape; preserve the complete messages without truncation."""
    if (not isinstance(request, dict)
            or set(request) != {"model", "messages", "format", "stream", "think", "options", "truncate", "shift"}
            or request["model"] != MODEL or request["think"] is not False
            or request["stream"] is not False or request["truncate"] is not False
            or request["shift"] is not False
            or request["options"] != {"temperature": 0, "num_predict": 512, "num_ctx": 24576}
            or not isinstance(request["format"], dict) or request["format"].get("type") != "object"):
        raise TokenCountingError("Unsupported pinned request shape/options/schema")
    messages = request["messages"]
    if (not isinstance(messages, list) or len(messages) != 2
            or any(not isinstance(m, dict) or set(m) != {"role", "content"}
                   or m["role"] != role or not isinstance(m["content"], str)
                   for m, role in zip(messages, ("system", "user")))):
        raise TokenCountingError("Only two text-only system/user messages are verified")
    return "".join(f"<|im_start|>{m['role']}\n{_trim_go(m['content'])}<|im_end|>\n"
                   for m in messages) + "<|im_start|>assistant\n<think>\n\n</think>\n\n"


def result(request, input_tokens, **metadata):
    return {"counter_version": VERSION, "renderer": RENDERER,
            "model": MODEL, "model_digest": MODEL_DIGEST, "local_manifest_sha256": MANIFEST_DIGEST,
            "gguf_sha256": GGUF_DIGEST,
            "dll_sha256": DLL_DIGEST, "llama_build": "6c01da627",
            "tokenizer": "gpt2/qwen35/248320/add_bos=false",
            "request_sha256": digest(request), "input_tokens": input_tokens,
            "output_headroom": 512, "template_headroom": SAFETY_TOKENS,
            "required_tokens": input_tokens + 512 + SAFETY_TOKENS,
            "schema_prompt_tokens": 0, "vocab_only": True, **metadata}


def _hash_file(path, expected, description):
    if not path.is_file():
        raise TokenCountingError(f"Missing {description}: {path}")
    with path.open("rb") as file:
        actual = hashlib.file_digest(file, "sha256").hexdigest()
    if actual != expected:
        raise TokenCountingError(f"Unverified {description} fingerprint: {actual}")


def verify_assets():
    """Metadata requests only. No runner/model scheduling endpoint is used."""
    if os.name != "nt" or platform.machine().lower() not in ("amd64", "x86_64"):
        raise TokenCountingError("Pinned native tokenizer requires Windows AMD64")
    url = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    if url not in ("http://127.0.0.1:11434", "http://localhost:11434"):
        raise TokenCountingError("Pinned tokenizer supports local Ollama only")
    with httpx.Client(timeout=3, trust_env=False) as client:
        def read(method, path, **kwargs):
            response = client.request(method, url + path, **kwargs)
            response.raise_for_status()
            return response.json()
        version = read("GET", "/api/version")
        tags = read("GET", "/api/tags")
        show = read("POST", "/api/show", json={"model": MODEL})
    validate_metadata(version, tags, show)
    models = Path(os.environ.get("OLLAMA_MODELS", str(Path.home() / ".ollama" / "models")))
    manifest = models / "manifests/registry.ollama.ai/library/qwen3.5/4b"
    _hash_file(manifest, MANIFEST_DIGEST, "local model manifest")
    layers = json.loads(manifest.read_bytes())["layers"]
    if not any(layer["digest"] == "sha256:" + GGUF_DIGEST
               and layer["mediaType"] == "application/vnd.ollama.image.model" for layer in layers):
        raise TokenCountingError("Pinned GGUF layer missing from manifest")
    blob = models / "blobs" / ("sha256-" + GGUF_DIGEST)
    dll = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Ollama/lib/ollama/libllama.dll"
    _hash_file(dll, DLL_DIGEST, "libllama.dll")
    _hash_file(blob, GGUF_DIGEST, "GGUF vocabulary/model")
    return dll, blob


def validate_metadata(version, tags, show):
    if version.get("version") != OLLAMA_VERSION:
        raise TokenCountingError("Unsupported Ollama version; expected " + OLLAMA_VERSION)
    if not any(m.get("name") == MODEL and m.get("digest") == MODEL_DIGEST
               for m in tags.get("models", [])):
        raise TokenCountingError("Missing model or incorrect Qwen model fingerprint")
    if (show.get("renderer") != "qwen3.5" or show.get("parser") != "qwen3.5"
            or show.get("template_source") != "renderer_parser"
            or show.get("template") != "{{ .Prompt }}" or show.get("system")):
        raise TokenCountingError("Unsupported renderer/template/system override")
    info = show.get("model_info", {})
    expected = {"general.architecture": "qwen35", "tokenizer.ggml.model": "gpt2",
                "tokenizer.ggml.pre": "qwen35", "tokenizer.ggml.add_bos_token": False}
    if any(info.get(k) != v for k, v in expected.items()):
        raise TokenCountingError("Unverified GGUF tokenizer identity")


class _Params(C.Structure):
    _fields_ = [("devices", C.c_void_p), ("tensor_buft_overrides", C.c_void_p),
        ("n_gpu_layers", C.c_int32), ("split_mode", C.c_int), ("load_mode", C.c_int),
        ("lazy_mode", C.c_int), ("main_gpu", C.c_int32), ("tensor_split", C.c_void_p),
        ("progress_callback", C.c_void_p), ("progress_callback_user_data", C.c_void_p),
        ("kv_overrides", C.c_void_p), ("vocab_only", C.c_bool), ("check_tensors", C.c_bool),
        ("use_extra_bufts", C.c_bool), ("no_host", C.c_bool), ("no_alloc", C.c_bool),
        ("load_mtp", C.c_bool)]


def native_counts(requests):
    prompts = [render(r).encode() for r in requests]
    started = time.monotonic()
    dll, blob = verify_assets()  # Verify ABI fingerprint before CDLL or by-value calls.
    if C.sizeof(C.c_void_p) != 8 or C.sizeof(_Params) != 80 or _Params.vocab_only.offset != 72:
        raise TokenCountingError("Unverified llama_model_params ABI layout")
    with os.add_dll_directory(str(dll.parent)):
        lib = C.CDLL(str(dll))
        callback_type = C.CFUNCTYPE(None, C.c_int, C.c_char_p, C.c_void_p)
        markers = []

        @callback_type
        def log(level, message, data):
            if message and b"vocab only - skipping tensors" in message:
                markers.append(True)

        lib.llama_log_set.argtypes = [callback_type, C.c_void_p]
        lib.llama_log_set.restype = None
        lib.llama_log_set(log, None)
        lib.llama_model_default_params.argtypes = []
        lib.llama_model_default_params.restype = _Params
        params = lib.llama_model_default_params()
        params.vocab_only = True
        params.n_gpu_layers = 0
        lib.llama_model_load_from_file.argtypes = [C.c_char_p, _Params]
        lib.llama_model_load_from_file.restype = C.c_void_p
        lib.llama_model_free.argtypes = [C.c_void_p]
        lib.llama_model_free.restype = None
        model = lib.llama_model_load_from_file(str(blob).encode(), params)
        if not model:
            raise TokenCountingError("Vocabulary-only initialization failed")
        try:
            if not markers:
                raise TokenCountingError("Native vocabulary-only load was not confirmed")
            lib.llama_model_get_vocab.argtypes = [C.c_void_p]
            lib.llama_model_get_vocab.restype = C.c_void_p
            vocab = lib.llama_model_get_vocab(model)
            if not vocab:
                raise TokenCountingError("Missing native vocabulary")
            lib.llama_tokenize.argtypes = [C.c_void_p, C.c_char_p, C.c_int32,
                C.POINTER(C.c_int32), C.c_int32, C.c_bool, C.c_bool]
            lib.llama_tokenize.restype = C.c_int32
            output = []
            for request, prompt in zip(requests, prompts):
                size = lib.llama_tokenize(vocab, prompt, len(prompt), None, 0, True, True)
                if size >= 0 or -size > MAX_PAYLOAD:
                    raise TokenCountingError("Invalid tokenizer buffer size")
                tokens = (C.c_int32 * -size)()
                count = lib.llama_tokenize(vocab, prompt, len(prompt), tokens, -size, True, True)
                if count != -size:
                    raise TokenCountingError("Inconsistent native tokenization result")
                output.append(result(request, count))
            elapsed = time.monotonic() - started
            for item in output:
                item.update(initialization_and_batch_seconds=elapsed, tensors_skipped=True)
            return output
        finally:
            lib.llama_model_free(model)


async def count_requests(requests):
    """Bounded disposable helper; cancellation kills/reaps only this own process."""
    if not 1 <= len(requests) <= MAX_BATCH:
        raise TokenCountingError("Tokenizer batch must contain 1..128 requests")
    for request in requests:
        render(request)
    payload = json.dumps(requests, ensure_ascii=False).encode()
    if len(payload) > MAX_PAYLOAD:
        raise TokenCountingError("Tokenizer payload exceeds 16 MiB")
    process = None
    try:
        async with asyncio.timeout(HELPER_TIMEOUT):
            process = await asyncio.create_subprocess_exec(sys.executable, "-B", "-m", __name__, "--worker",
                cwd=ROOT, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            output, _ = await process.communicate(payload)
            if process.returncode != 0:
                raise TokenCountingError("Vocabulary helper failed/crashed (exit " + str(process.returncode) + ")")
            if len(output) > MAX_PAYLOAD:
                raise TokenCountingError("Oversized tokenizer result")
            data = json.loads(output)
            if "error" in data:
                raise TokenCountingError(data["error"])
            counts = data["counts"]
            if len(counts) != len(requests):
                raise TokenCountingError("Tokenizer result count mismatch")
            for request, item in zip(requests, counts):
                n = item.get("input_tokens")
                if type(n) is not int or n < 0 or n > MAX_PAYLOAD:
                    raise TokenCountingError("Invalid input token count")
                expected = result(request, n)
                if any(item.get(key) != value for key, value in expected.items()) or item.get("tensors_skipped") is not True:
                    raise TokenCountingError("Unverified tokenizer result identity")
            return counts
    except asyncio.CancelledError:
        raise
    except TokenCountingError:
        raise
    except Exception as exc:
        raise TokenCountingError(f"Tokenizer unavailable: {type(exc).__name__}: {exc}") from exc
    finally:
        if process is not None and process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
            try:
                await asyncio.wait_for(process.wait(), 5)
            except TimeoutError as exc:
                raise TokenCountingError("Tokenizer process did not reap within cleanup budget") from exc


if __name__ == "__main__":
    # Private helper protocol. No command here starts an Ollama runner.
    try:
        if sys.argv[1:] != ["--worker"]:
            raise TokenCountingError("Only the internal vocabulary helper is supported")
        payload = sys.stdin.buffer.read(MAX_PAYLOAD + 1)
        requests = json.loads(payload)
        if len(payload) > MAX_PAYLOAD or not isinstance(requests, list) or not 1 <= len(requests) <= MAX_BATCH:
            raise TokenCountingError("Invalid bounded helper payload")
        response = {"counts": native_counts(requests)}
    except Exception as exc:
        response = {"error": f"{type(exc).__name__}: {exc}"}
    sys.stdout.buffer.write(json.dumps(response, ensure_ascii=False).encode())
