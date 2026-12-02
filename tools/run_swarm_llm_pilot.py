"""One opt-in, supervised Swarm qualification; preview never starts a runtime.

Peer visibility proves participation, not causal influence or mission success.
Mock verification is explicitly separate from live qualification.
"""
import argparse
import asyncio
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from urllib.parse import urlparse
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import httpx
from backend.app.providers import InvalidDecision, project_candidate_input
from backend.app.runs import Run, TERMINAL, source_fingerprint
from backend.app.settings import engine_python
from backend.app.storage import Store, now
from packages.contracts.capabilities import ENGINE_LOCKS
from packages.contracts.models import ActionProposal, EpisodeConfig
from tools.pilot_watchdog import supervise
from tools.run_bounded_llm_e2e import (available_ram_gb, fixed_config,
    native_completion, transcript_rows, _force_kill_engine)
from tools.run_hierarchy_llm_pilot import PilotCognition

MAX_TICKS, MAX_REQUESTS, TEAM_TOKENS, MAX_SECONDS = 8, 12, 60000, 900
MODEL = "qwen3.5:4b"
OLLAMA_VERSION = "0.40.16"  # Version observed in the successful Hierarchy pilot.
MODEL_DIGEST = "d8b0f5e9760cd1682034f292d7ef72ec46f432149be0df7574bf2d6e92e38c04"
OUTPUT_BASE = ROOT / ".local/swarm-llm-pilot"
FULL = "FULL_SWARM_MECHANISM_QUALIFICATION"
PARTIAL = "PARTIAL_COORDINATION_LOCAL_EXECUTION"


def pilot_config():
    data = fixed_config().model_dump()
    data["name"] = "Bounded local Qwen two-worker Swarm qualification"
    data["team"].update(architecture="swarm", workers=2)
    # Shared PilotCognition and httpx both read this Swarm-only value. The
    # absolute execution deadline still clamps every original/repair request.
    data["cognition"].update(max_team_tokens=TEAM_TOKENS, ollama_num_ctx=24576,
                             timeout_seconds=300)
    return EpisodeConfig.model_validate(data)


class SwarmCognition(PilotCognition):
    """Reuse the charged request cap, absolute timeout and validated worker log."""
    async def complete(self, role, actor, view, schema, fallback):
        if role != "worker" or actor not in ("Red_0", "Red_1"):
            raise InvalidDecision("Swarm qualification forbids coordinator/unknown roles")
        if self.config.provider != "ollama" or self.config.model != MODEL:
            raise InvalidDecision("Swarm qualification requires the reviewed Ollama model")
        result = await super().complete(role, actor, view, schema, fallback)
        response = transcript_rows(self.path)[-1].get("response", {})
        if (response.get("model") != MODEL or response.get("done") is not True
                or response.get("done_reason") != "stop"):
            raise InvalidDecision("Provider did not confirm the exact model and a complete response")
        return result

    async def worker(self, actor, view, preferred):
        result = await super().worker(actor, view, preferred)
        self.decisions[-1]["provider_call"] = self.calls
        return result

    async def coordinator(self, view, default):
        raise InvalidDecision("No coordinator exists in this Swarm pilot")


def verified_reply(decision, rows):
    """Require a recorded, successful HTTP-provider result matching validation.

    Cognition raises on non-2xx HTTP responses. Configuration/is_llm alone is
    insufficient. Test transports can imitate HTTP, so live status additionally
    requires the explicit live entrypoint and the pinned engine handshake.
    """
    index = decision.get("provider_call", 0) - 1
    dispatched = [r for r in rows if r.get("dispatched")]
    if not 0 <= index < len(dispatched):
        return False
    row = dispatched[index]
    response = row.get("response", {})
    request = row.get("request", {})
    if (row.get("error") or row.get("role") != "worker"
            or row.get("actor") != decision["actor"]
            or request.get("model") != MODEL or response.get("model") != MODEL
            or request.get("think") is not False or request.get("truncate") is not False
            or request.get("shift") is not False
            or request.get("options") != {"temperature": 0, "num_predict": 512, "num_ctx": 24576}
            or response.get("done") is not True or response.get("done_reason") != "stop"
            or response.get("eval_count", 0) <= 0 or response.get("total_duration", 0) <= 0):
        return False
    try:
        parsed = ActionProposal.model_validate(json.loads(response["message"]["content"])).model_dump()
    except (KeyError, TypeError, ValueError):
        return False
    wire_input = json.loads(json.dumps(decision["input"]))
    if "candidate_projection" in row:
        wire_input, audit = project_candidate_input(wire_input)
        if row["candidate_projection"] != audit:
            return False
    return (parsed == decision["proposal"] and decision.get("validation") == "passed"
            and all(row["input"].get(k) == v for k, v in wire_input.items()))


def peer_receipts(decision, decisions, rows, frames, delay):
    """Join actual enqueue/delivery records to the receiver's later HTTP input."""
    receipts = []
    if not verified_reply(decision, rows):
        return receipts
    for message in decision["input"].get("inbox", []):
        created, resolved = message.get("created_tick", -1), message.get("resolved_tick", -1)
        if (message.get("kind") != "claim" or message.get("status") != "delivered"
                or message.get("sender") not in ("Red_0", "Red_1")
                or message.get("sender") == decision["actor"]
                or message.get("recipient") != decision["actor"]
                or not created + 1 + delay <= resolved <= decision["tick"]):
            continue
        emitted = next((m for f in frames if f["tick"] == created
            for m in f.get("messages", []) if m["id"] == message["id"]
            and m["status"] == "pending"), None)
        delivered = next((m for f in frames for m in f.get("delivery_events", [])
                          if m == message), None)
        if not emitted or not delivered:
            continue
        if any(emitted.get(k) != message.get(k) for k in
               ("sender", "recipient", "kind", "payload", "evidence_ids", "created_tick", "due_tick")):
            continue
        sender = next((d for d in reversed(decisions)
            if d["actor"] == message["sender"] and d["tick"] <= created
            and d["proposal"] == message["payload"].get("proposal")
            and verified_reply(d, rows)), None)
        if sender:
            receipts.append({"message": copy.deepcopy(message),
                "sender_provider_call": sender["provider_call"],
                "receiver_provider_call": decision["provider_call"],
                "receiver_tick": decision["tick"], "causal_influence_established": False})
    return receipts


def collect_cycles(run, submissions, cycles):
    rows = transcript_rows(run.cognition.path)
    frame = run.frames[-1]
    for action in frame.get("actions", []):
        if not action.get("submitted") or not action.get("valid") or action.get("rejection"):
            continue
        if action["proposal"]["action"] == "Sleep":
            continue
        decision = next((d for d in reversed(run.cognition.decisions)
            if d["actor"] == action["actor"] and d["tick"] == frame["tick"]
            and d["proposal"] == action["proposal"] and verified_reply(d, rows)), None)
        if decision:
            submissions[(action["actor"], action["started_tick"])] = {
                "tick": frame["tick"], "proposal": action["proposal"],
                "decision": decision, "admission": action,
                "peer_receipts": peer_receipts(decision, run.cognition.decisions, rows,
                                               run.frames, run.config.communication.extra_delay)}
    for actor in run.actors:
        completed = native_completion(dict(frame, actions=[a for a in frame.get("actions", [])
                                                          if a["actor"] == actor]), submissions)
        if (completed and completed["native_action"].get("outcome") in ("TRUE", "FALSE")
                and completed["native_action"]["outcome"] == completed["joint_execution"]["outcome"]
                and completed["follow_up_observation_delta"].get("actor") == actor
                and completed["follow_up_observation_delta"].get("tick", -1) >= completed["completed_tick"]):
            source = submissions[(actor, completed["native_action"]["started_tick"])]
            # Keep a later peer-visible cycle even if an earlier local cycle exists.
            if actor not in cycles or source["peer_receipts"]:
                cycles[actor] = dict(completed, peer_receipts=source["peer_receipts"])


def assess(run, cycles):
    rows = transcript_rows(run.cognition.path)
    if any(r.get("role") != "worker" or r.get("actor") not in run.actors for r in rows):
        return "FAILURE", "unexpected_provider_role"
    responders = {d["actor"] for d in run.cognition.decisions if verified_reply(d, rows)}
    if responders == set(run.actors) and any(c["peer_receipts"] for c in cycles.values()):
        return FULL, "delivered_peer_message_in_model_decision_and_completed_native_action"
    if cycles:
        return PARTIAL, "local_execution_without_complete_peer_participation_evidence"
    return "INCONCLUSIVE", "no_qualifying_native_completion"


async def run_pilot(config, root, *, execution_mode, max_seconds=MAX_SECONDS):
    """One incremental episode; CLI supplies live mode only after preflight/GO."""
    if execution_mode not in ("mock", "live") or config.model_dump() != pilot_config().model_dump():
        raise ValueError("Use an explicit mode and exactly the reviewed Swarm configuration")
    root = Path(root)
    if root.exists() and any(p.name not in ("preflight.json", "pilot-console.log") for p in root.iterdir()):
        raise ValueError("Evidence destination is not fresh; historical data will not be overwritten")
    started = time.monotonic()
    deadline = started + max_seconds
    reserve = min(10, max_seconds / 3)
    execution_deadline, cleanup_deadline = deadline - 2 * reserve, deadline - reserve
    store = Store(root)
    run = Run(config, store)
    run.cognition = SwarmCognition(config.cognition, run.directory / "provider-transcripts.jsonl")
    run.cognition.execution_deadline = execution_deadline
    assessment, reason, error = "INCONCLUSIVE", "tick_limit", None
    cycles, submissions = {}, {}
    cleanup = "not_started"
    try:
        async with asyncio.timeout_at(execution_deadline):
            await run.initialize()
            if run.actors != ["Red_0", "Red_1"] or run.bus.reasoners != run.actors:
                raise InvalidDecision("Expected exactly two workers and no coordinator")
            if execution_mode == "live":
                versions = json.loads((run.directory / "manifest.json").read_text())["versions"]
                lock = ENGINE_LOCKS[config.scenario.profile]
                if (any(versions.get(k) != lock[k] for k in ("engine_commit", "gym", "numpy"))
                        or not versions.get("python", "").startswith(lock["python_prefix"])
                        or versions.get("upstream_dirty") is not False
                        or config.scenario.profile not in versions.get("capabilities", [])):
                    raise InvalidDecision("Live qualification requires the pinned native engine handshake")
            for _ in range(MAX_TICKS):
                if run.meta["status"] in TERMINAL:
                    reason = run.meta.get("termination_reason") or "run_closed"
                    break
                run.cognition.tick = run.meta["tick"] + 1
                previous = run.meta["tick"]
                await run.advance()
                if run.meta["tick"] == previous:
                    reason = run.meta.get("termination_reason") or "no_tick_completed"
                    break
                collect_cycles(run, submissions, cycles)
                assessment, observed = assess(run, cycles)
                if assessment in (FULL, "FAILURE"):
                    reason = observed
                    break
            if assessment != FULL:
                reason = ("provider_request_limit" if run.cognition.cap_reached else
                          run.meta.get("termination_reason") or reason)
                assessment, _ = assess(run, cycles)
                if reason in ("invalid_decision", "runtime_error", "initialization_error"):
                    assessment = "FAILURE"
                    error = run.meta.get("error")
    except TimeoutError as exc:
        assessment = "INCONCLUSIVE"
        reason = "wall_time_limit" if time.monotonic() >= execution_deadline else "provider_timeout"
        error = str(exc)
    except asyncio.CancelledError:
        assessment, reason = "INCONCLUSIVE", "cancelled"
        raise
    except Exception as exc:
        assessment, reason, error = "FAILURE", "technical_error", f"{type(exc).__name__}: {exc}"
    finally:
        try:
            async with asyncio.timeout_at(cleanup_deadline):
                await run.stop()
            cleanup = "completed"
        except Exception as exc:
            cleanup = f"{type(exc).__name__}: {exc}"
            try:
                cleanup += ":" + await _force_kill_engine(run, cleanup_deadline)
            except Exception as kill_exc:
                cleanup += f":{type(kill_exc).__name__}:{kill_exc}"
            assessment, reason = "FAILURE", "cleanup_error"
        rows = transcript_rows(run.cognition.path)
        known = sum(r.get("charged_tokens", 0) for r in rows if r.get("usage_status") != "unknown_reserved")
        unknown = sum(r.get("charged_tokens", 0) for r in rows if r.get("usage_status") == "unknown_reserved")
        artifact = {"execution_mode": execution_mode,
            "outcome": assessment if execution_mode == "live" else "MOCK_ONLY",
            "assessment": assessment, "reason": reason, "error": error,
            "live_qualified": False,  # Only the parent's receipt can confirm this.
            "live_qualification_candidate": execution_mode == "live" and assessment == FULL,
            "causal_influence_established": False,
            "purpose": "engineering qualification only; not mission success or scientific comparison",
            "run_id": run.id, "ended_at": now(), "config": config.model_dump(),
            "source_fingerprint": run.meta["code_fingerprint"],
            "harness_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "limits": {"ticks": MAX_TICKS, "requests_including_repairs": MAX_REQUESTS,
                       "accounted_tokens": TEAM_TOKENS, "wall_seconds_best_effort": max_seconds},
            "execution_budget_seconds": execution_deadline - started,
            "supervisor_authority": str(root / "supervisor-result.json"),
            "cleanup_status": cleanup, "ticks": run.meta["tick"],
            "provider": run.cognition.summary(), "known_tokens": known,
            "unknown_reserved_tokens": unknown,
            "responses": [{"actor": r["actor"], "role": r["role"], "input": r["input"],
                "request": r.get("request"), "raw_final_content": r.get("response", {}).get("message", {}).get("content"),
                "model_returned": r.get("response", {}).get("model"),
                "error": r.get("error"), "latency_seconds": r.get("latency_seconds")}
                for r in rows], "validated_decisions": run.cognition.decisions,
            "completed_cycles": cycles,
            "tick_records": [{k: f.get(k) for k in ("tick", "actions", "messages", "delivery_events", "execution_trace")}
                             for f in run.frames],
            "researcher_truth": "Separate world/qualification/frames; never part of cognition input",
            "elapsed_before_persistence_seconds": time.monotonic() - started}
        path = run.directory / "swarm-pilot-result.json"
        store.write_json(path, artifact)
        elapsed = time.monotonic() - started
        artifact["elapsed_including_persistence_seconds"] = elapsed
        if elapsed > max_seconds:
            artifact.update(assessment="INCONCLUSIVE", reason="wall_budget_overrun",
                            live_qualification_candidate=False)
            if execution_mode == "live":
                artifact["outcome"] = "INCONCLUSIVE"
        store.write_json(path, artifact)
    return artifact


def read_command(args, **kwargs):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=20, **kwargs).stdout.strip()


def powershell_executable():
    """Both 5.1 and 7 support this CIM query; prefer Windows PowerShell on PATH."""
    for name in ("powershell.exe", "pwsh.exe"):
        found = shutil.which(name)
        if found and Path(found).is_file():
            return str(Path(found).resolve())
    windows = os.environ.get("SystemRoot")
    if windows and Path(windows).is_absolute():
        standard = Path(windows) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        if standard.is_file():
            return str(standard.resolve())
    raise RuntimeError("No supported PowerShell executable found: checked powershell.exe and "
                       "pwsh.exe on PATH, then SystemRoot/System32/WindowsPowerShell/v1.0/powershell.exe")


def inspect_python_processes():
    executable = powershell_executable()
    # Terminate on CIM errors in either shell. An explicit array also makes an
    # empty successful result distinguishable from missing/invalid stdout.
    script = ('$ErrorActionPreference = "Stop"; ConvertTo-Json -Compress -InputObject @('
        'Get-CimInstance Win32_Process | Where-Object {$_.Name -eq "python.exe"} | '
        'Select-Object ProcessId,ParentProcessId,CommandLine)')
    try:
        output = read_command([executable, "-NoProfile", "-NonInteractive", "-Command", script])
    except (OSError, subprocess.SubprocessError) as exc:
        detail = (f"exit code {exc.returncode}" if isinstance(exc, subprocess.CalledProcessError)
                  else f"{type(exc).__name__}: {exc}")
        raise RuntimeError(f"PowerShell process inspection failed using {executable}: {detail}") from exc
    try:
        processes = json.loads(output)
        if isinstance(processes, dict):
            processes = [processes]
        if not isinstance(processes, list) or any(
                not isinstance(p, dict)
                or not {"ProcessId", "ParentProcessId", "CommandLine"} <= p.keys()
                or type(p["ProcessId"]) is not int or p["ProcessId"] <= 0
                or type(p["ParentProcessId"]) is not int or p["ParentProcessId"] < 0
                or not (p["CommandLine"] is None or isinstance(p["CommandLine"], str))
                for p in processes):
            raise ValueError("Expected process records with PID, parent PID and command line")
    except (TypeError, ValueError) as exc:
        raise RuntimeError(f"PowerShell process inspection returned malformed JSON/process records "
                           f"using {executable}; competing-process safety check cannot complete") from exc
    return executable, processes


def qualification_receipt(root, supervisor):
    """Parent authority: an interrupted/late child can never qualify a live run."""
    paths = list(Path(root).glob("runs/*/swarm-pilot-result.json"))
    child = json.loads(paths[0].read_text()) if len(paths) == 1 else {}
    normal = (supervisor.get("status") == "child_exited" and supervisor.get("returncode") == 0
              and not supervisor.get("deadline_exceeded")
              and (not supervisor.get("idle_sleep_prevention_requested")
                   or supervisor.get("idle_sleep_prevention_released") is True))
    outcome = child.get("outcome", "INCONCLUSIVE") if normal else supervisor.get("status", "INCONCLUSIVE")
    record = {"outcome": outcome, "live_qualified": bool(normal
        and child.get("execution_mode") == "live" and child.get("live_qualification_candidate")
        and child.get("assessment") == FULL and child.get("cleanup_status") == "completed"),
        "supervisor": supervisor, "child_result": str(paths[0]) if len(paths) == 1 else None,
        "reason": child.get("reason") if normal else "supervisor_prevents_qualification"}
    (Path(root) / "qualification-receipt.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    return record


def preflight(root):
    """Read-only readiness checks; no chat, engine episode, download or settings change."""
    if os.name != "nt":
        raise RuntimeError("This pilot requires Windows Job Object supervision")
    root = Path(root).resolve()
    if root.parent != OUTPUT_BASE.resolve() or root.exists():
        raise RuntimeError("Use a fresh dedicated Swarm evidence destination")
    branch = read_command(["git", "branch", "--show-current"], cwd=ROOT)
    if branch != "research-workbench":
        raise RuntimeError("Expected research-workbench; no branch will be switched")
    ram, free = available_ram_gb(), shutil.disk_usage(ROOT).free / 2**30
    if ram < 5 or free < 2:
        raise RuntimeError(f"Need >=5 GiB available RAM and >=2 GiB free disk; found {ram:.3f}/{free:.3f}")
    endpoint = urlparse(os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434"))
    if endpoint.scheme != "http" or endpoint.hostname not in ("localhost", "127.0.0.1", "::1") or endpoint.path not in ("", "/"):
        raise RuntimeError("Only the local Ollama root endpoint is permitted")
    url = endpoint.geturl().rstrip("/")
    with httpx.Client(timeout=5, trust_env=False) as client:
        version = client.get(url + "/api/version"); version.raise_for_status()
        models = client.get(url + "/api/tags"); models.raise_for_status()
        loaded = client.get(url + "/api/ps"); loaded.raise_for_status()
    if version.json().get("version") != OLLAMA_VERSION:
        raise RuntimeError("Ollama version differs from the qualified runtime; review before execution")
    model = next((m for m in models.json()["models"] if m.get("name") == MODEL), None)
    if not model or model.get("digest") != MODEL_DIGEST:
        raise RuntimeError("The exact reviewed local Qwen model is unavailable; no model will be downloaded")
    checkout = Path(os.environ.get("CYBORG_CC4_CHECKOUT", ROOT / ".engine/cc4/checkout"))
    lock = ENGINE_LOCKS["enterprise_cc4_research"]
    if (read_command(["git", "-C", str(checkout), "rev-parse", "HEAD"]) != lock["engine_commit"]
            or read_command(["git", "-C", str(checkout), "status", "--porcelain"])):
        raise RuntimeError("Pinned CC4 checkout is missing, changed or dirty")
    python = engine_python("enterprise_cc4_research")
    script = ("import sys,json,importlib.metadata as m;sys.path[:0]=sys.argv[1:];"
              "import packages.engine_worker.cc4.research.runtime;"
              "print(json.dumps({'python':sys.version.split()[0],'gym':m.version('gym'),'numpy':m.version('numpy')}))")
    versions = json.loads(read_command([python, "-B", "-c", script, str(checkout), str(ROOT)], cwd=ROOT))
    if not versions["python"].startswith(lock["python_prefix"]) or any(versions[k] != lock[k] for k in ("gym", "numpy")):
        raise RuntimeError("CC4 environment differs from the reviewed runtime")
    # Inspect Python processes only; never terminate anything or expose other
    # applications' command lines. Keep all ancestor launcher PIDs out of matches.
    powershell, processes = inspect_python_processes()
    ancestors, pid = {os.getpid()}, os.getpid()
    parents = {p["ProcessId"]: p["ParentProcessId"] for p in processes}
    while pid in parents and parents[pid] not in ancestors:
        pid = parents[pid]; ancestors.add(pid)
    competing = [p["ProcessId"] for p in processes if p["ProcessId"] not in ancestors
        and any(s in (p.get("CommandLine") or "") for s in
            ("run_swarm_llm_pilot", "run_hierarchy_llm_pilot", "run_bounded_llm_e2e",
             "run_local_llm_acceptance", "engine_worker", "run_development_pilot", "-m pytest",
             "backend.app.cli"))]
    if competing:
        raise RuntimeError(f"Competing or uncontrolled experiment processes: {competing}")
    return {"branch": branch, "HEAD": read_command(["git", "rev-parse", "HEAD"], cwd=ROOT),
        "git_status": read_command(["git", "status", "--short", "--untracked-files=all"], cwd=ROOT),
        "source_fingerprint": source_fingerprint(),
        "harness_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "watchdog_sha256": hashlib.sha256((ROOT / "tools/pilot_watchdog.py").read_bytes()).hexdigest(),
        "RAM_available_GiB": ram, "disk_free_GiB": free, "ollama_version": version.json(),
        "model": model, "loaded_models": loaded.json(), "engine_python": python,
        "engine_versions": versions, "engine_commit": lock["engine_commit"],
        "powershell_executable": powershell, "competing_pids": competing}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--allow-local-model", action="store_true")
    parser.add_argument("--keep-awake", action="store_true", help="Opt in for this pilot only; released by supervisor")
    parser.add_argument("--supervised-root", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    config = pilot_config()
    if not (args.execute and args.allow_local_model):
        print(json.dumps({"status": "preview_only", "config": config.model_dump(),
            "limits": {"ticks": MAX_TICKS, "requests": MAX_REQUESTS, "tokens": TEAM_TOKENS,
                       "seconds_best_effort": MAX_SECONDS}, "keep_awake_default": False}))
        return
    if args.supervised_root is not None:
        root = args.supervised_root.resolve()
        if root.parent != OUTPUT_BASE.resolve() or sys.stdin.readline().strip() != "GO":
            raise RuntimeError("A gated Job Object supervisor is required")
        evidence = json.loads((root / "preflight.json").read_text())
        if (evidence["source_fingerprint"] != source_fingerprint()
                or evidence["harness_sha256"] != hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
                or evidence["watchdog_sha256"] != hashlib.sha256((ROOT / "tools/pilot_watchdog.py").read_bytes()).hexdigest()):
            raise RuntimeError("Source changed after preflight; no episode will be started")
        if available_ram_gb() < 5:
            raise RuntimeError("RAM dropped below 5 GiB before child initialization")
        result = asyncio.run(run_pilot(config, root, execution_mode="live"))
        print(json.dumps({"outcome": result["outcome"], "reason": result["reason"],
                          "result": str(root / "runs" / result["run_id"] / "swarm-pilot-result.json")}))
        return
    OUTPUT_BASE.mkdir(parents=True, exist_ok=True)
    lock = OUTPUT_BASE / "active.lock"
    # O_EXCL: an existing/stale lease stops execution; never remove another run's lock.
    with lock.open("x", encoding="utf-8") as lease:
        lease.write(str(os.getpid()))
    try:
        root = OUTPUT_BASE / uuid4().hex
        evidence = preflight(root)
        root.mkdir(exist_ok=False)
        (root / "preflight.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        try:
            record = supervise([sys.executable, "-B", str(Path(__file__).resolve()),
                "--execute", "--allow-local-model", "--supervised-root", str(root)], root,
                max_seconds=MAX_SECONDS, evidence_seconds=10, keep_awake=args.keep_awake)
        except BaseException:
            path = root / "supervisor-result.json"
            record = json.loads(path.read_text()) if path.exists() else {"status": "supervisor_error"}
            qualification_receipt(root, record)
            raise
        receipt = qualification_receipt(root, record)
        print(json.dumps(dict(receipt, evidence_root=str(root))))
    finally:
        lock.unlink()


if __name__ == "__main__":
    main()
