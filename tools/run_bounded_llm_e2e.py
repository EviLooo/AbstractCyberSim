"""One local, bounded CC4 software acceptance run; never a research sweep.

Nothing runs on import or without both explicit execution flags. The same
entry point can be exercised with mocked HTTP responses in focused tests.
"""
import argparse
import asyncio
import ctypes
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from urllib.parse import urlparse
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.providers import BudgetExceeded, Cognition
from backend.app.runs import Run
from backend.app.storage import Store, now
from packages.contracts.models import ActionProposal, EpisodeConfig

MAX_TICKS = 8
MAX_REQUESTS = 4
MAX_SECONDS = 300
MODEL = "qwen3.5:4b"
FIXTURE = ROOT / "configs/research-investigate.json"


class CappedCognition(Cognition):
    """Gate every worker/repair HTTP request before Cognition dispatches it."""

    def __init__(self, config, transcript_path, limit=MAX_REQUESTS):
        super().__init__(config, transcript_path)
        self.limit = limit
        self.cap_reached = False
        self.execution_deadline = None
        self.deadline_reached = False

    async def complete(self, role, actor, view, schema, fallback):
        if self.config.provider != "scripted" and self.calls >= self.limit:
            self.cap_reached = True
            raise BudgetExceeded("Bounded acceptance provider request cap reached before dispatch")
        if self.execution_deadline is not None and time.monotonic() >= self.execution_deadline:
            self.deadline_reached = True
            raise TimeoutError("Bounded acceptance execution deadline reached before dispatch")
        return await super().complete(role, actor, view, schema, fallback)


def fixed_config():
    """Derive the one-worker fixture in memory; never change the saved preset."""
    data = json.loads(FIXTURE.read_text(encoding="utf-8-sig"))
    data["name"] = "Bounded local Qwen CC4 software acceptance"
    data["purpose"] = "exploration"
    data["team"].update(architecture="independent", workers=1)
    data["cognition"].update(provider="ollama", scripted_policy="legacy", model=MODEL,
                              temperature=0, timeout_seconds=180)
    data["schedule"]["max_ticks"] = MAX_TICKS
    config = EpisodeConfig.model_validate(data)
    if (config.schema_version, config.scenario.profile, config.scenario.world_seed,
            config.team.architecture, config.team.workers, config.cognition.model,
            config.cognition.provider, config.cognition.temperature) != (
            "2.0", "enterprise_cc4_research", 100, "independent", 1, MODEL, "ollama", 0):
        raise ValueError("Bounded acceptance fixture differs from the reviewed configuration")
    return config


def transcript_rows(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def decision_evidence(row):
    """Record final content only; never copy hidden reasoning into the result."""
    raw = row.get("response", {}).get("message", {}).get("content")
    item = {"role": row["role"], "actor": row["actor"], "input": row["input"],
            "raw_final_content": raw, "think": row.get("think"),
            "latency_seconds": row.get("latency_seconds"),
            "prompt_eval_count": row.get("response", {}).get("prompt_eval_count"),
            "eval_count": row.get("response", {}).get("eval_count"),
            "done_reason": row.get("response", {}).get("done_reason"),
            "format_repair": "format_repair" in row.get("input", {})}
    try:
        item["parsed_proposal"] = ActionProposal.model_validate(json.loads(raw)).model_dump()
        item["validation"] = "passed"
    except (TypeError, ValueError) as exc:
        item["validation"] = "failed"
        item["validation_error"] = str(exc)
    if row.get("error"):
        item["provider_error"] = row["error"]
    return item


def native_completion(frame, submissions):
    """Require a validated provider submission and its later joint execution."""
    for action in frame.get("actions", []):
        if (action.get("proposal", {}).get("action") == "Sleep"
                or action.get("lifecycle") != "completed" or not action.get("valid")
                or action.get("rejection")):
            continue
        source = submissions.get((action["actor"], action.get("started_tick")))
        if not source or source["proposal"] != action["proposal"]:
            continue
        joint = next((item for item in frame.get("execution_trace", [])
                      if item.get("actor") == action["actor"] and item.get("phase") == "joint"), None)
        follow_up = frame.get("private_views", {}).get(action["actor"])
        if (joint is not None and joint.get("action")
                and not str(joint["action"]).startswith("Sleep")
                and joint.get("outcome") in ("TRUE", "FALSE")
                and follow_up is not None):
            return {"submitted_tick": source["tick"], "completed_tick": frame["tick"],
                    "validated_decision": source["decision"],
                    "admission": source["admission"], "native_action": action,
                    "joint_execution": joint, "follow_up_private_view": follow_up,
                    "follow_up_observation_delta": frame["observations"][action["actor"]]}
    return None


async def _force_kill_engine(run, deadline):
    """Best effort if Run.stop was cancelled while its child was still alive."""
    engine = getattr(run, "engine", None)
    process = getattr(engine, "process", None)
    if process is None:
        return "no_process"
    if process.returncode is None:
        try:
            process.kill()
        except ProcessLookupError:
            pass
    remaining = deadline - time.monotonic()
    if remaining > 0:
        try:
            await asyncio.wait_for(process.wait(), timeout=remaining)
            engine.process = None
        except TimeoutError:
            return "kill_sent_wait_timed_out"
    if hasattr(engine, "log") and not engine.log.closed:
        engine.log.close()
    return "killed_or_exited" if process.returncode is not None else "kill_sent"


async def run_bounded(config, root, *, max_seconds=MAX_SECONDS):
    """Advance one Run serially and stop at the first proven native completion."""
    started = time.monotonic()
    deadline = started + max_seconds
    cleanup_reserve = min(10, max_seconds / 3)
    evidence_reserve = min(10, max_seconds / 3)
    execution_deadline = deadline - cleanup_reserve - evidence_reserve
    cleanup_deadline = deadline - evidence_reserve
    if config.model_dump() != fixed_config().model_dump():
        raise ValueError("This tool accepts only the fixed, one-worker research fixture")
    store = Store(Path(root))
    run = Run(config, store)
    run.cognition = CappedCognition(config.cognition, run.directory / "provider-transcripts.jsonl")
    run.cognition.execution_deadline = execution_deadline
    outcome, reason, completed = "INCONCLUSIVE", "not_started", None
    decisions, submissions, tick_actions = [], {}, []
    error = None
    cleanup_status = "not_started"
    try:
        # One absolute clock covers setup, execution, cleanup and persistence.
        async with asyncio.timeout_at(execution_deadline):
            await run.initialize()
            reason = "tick_limit"
            for _ in range(MAX_TICKS):
                if run.meta["status"] in ("completed", "stopped", "errored", "interrupted"):
                    reason = run.meta.get("termination_reason") or "run_closed"
                    break
                if run.cognition.calls >= MAX_REQUESTS and not any(
                        m.view.get("pending_action") for m in run.memory.values()):
                    reason = "provider_request_limit"
                    break
                prior = len(decisions)
                previous_tick = run.meta["tick"]
                await run.advance()
                frame = run.frames[-1]
                if frame["tick"] > previous_tick:
                    tick_actions.append({"tick": frame["tick"],
                                         "actions": frame.get("actions", []),
                                         "organization_decisions": frame.get("decisions", {})})
                new = [decision_evidence(row) for row in
                       transcript_rows(run.cognition.path)[prior:]]
                decisions.extend(new)
                for action in frame.get("actions", []):
                    if (not action.get("submitted") or not action.get("valid")
                            or action.get("rejection") or action["proposal"]["action"] == "Sleep"):
                        continue
                    matched = next((item for item in reversed(new)
                                    if item["role"] == "worker" and item["validation"] == "passed"
                                    and item["parsed_proposal"] == action["proposal"]), None)
                    if matched:
                        submissions[(action["actor"], action["started_tick"])] = {
                            "tick": frame["tick"], "proposal": action["proposal"],
                            "decision": matched, "admission": action}
                completed = native_completion(frame, submissions)
                if completed:
                    outcome, reason = "SUCCESS", "first_completed_provider_native_action"
                    break
                if run.meta["status"] in ("completed", "stopped", "errored", "interrupted"):
                    reason = run.meta.get("termination_reason") or "run_closed"
                    break
            if run.cognition.cap_reached:
                reason = "provider_request_limit"
            elif run.cognition.deadline_reached:
                reason = "wall_time_limit"
    except TimeoutError as exc:
        if time.monotonic() >= execution_deadline or run.cognition.deadline_reached:
            reason = "wall_time_limit"
        else:
            outcome, reason, error = "FAILURE", "runtime_timeout", f"{type(exc).__name__}: {exc}"
    except asyncio.CancelledError:
        reason = "cancelled"
        raise
    except Exception as exc:
        outcome, reason, error = "FAILURE", "technical_error", f"{type(exc).__name__}: {exc}"
    finally:
        try:
            async with asyncio.timeout_at(cleanup_deadline):
                await run.stop()
            cleanup_status = "completed"
        except TimeoutError:
            cleanup_status = "timed_out"
            if outcome == "SUCCESS":
                outcome, reason = "FAILURE", "cleanup_timeout"
            try:
                cleanup_status += ":" + await _force_kill_engine(run, cleanup_deadline)
            except Exception as exc:
                cleanup_status += f":kill_error:{type(exc).__name__}:{exc}"
        except Exception as exc:
            outcome, reason = "FAILURE", "cleanup_error"
            error = f"{type(exc).__name__}: {exc}"
            try:
                cleanup_status = "error:" + await _force_kill_engine(run, cleanup_deadline)
            except Exception as close_exc:
                error += f"; engine close: {type(close_exc).__name__}: {close_exc}"
        if reason not in ("first_completed_provider_native_action", "tick_limit",
                          "provider_request_limit", "wall_time_limit", "cancelled") and outcome != "FAILURE":
            outcome = "FAILURE"
        if len(decisions) < run.cognition.calls:
            decisions = [decision_evidence(row) for row in transcript_rows(run.cognition.path)]
        artifact = {"outcome": outcome, "reason": reason, "error": error,
                    "started_at": run.meta["created_at"], "ended_at": now(),
                    "elapsed_before_persistence_seconds": time.monotonic() - started,
                    "elapsed_includes_persistence": False,
                    "cleanup_status": cleanup_status,
                    "deadline_budget_seconds": max_seconds,
                    "execution_budget_seconds": execution_deadline - started,
                    "cleanup_budget_seconds": cleanup_reserve,
                    "evidence_budget_seconds": evidence_reserve,
                    "limits": {"ticks": MAX_TICKS, "provider_requests": MAX_REQUESTS,
                               "wall_seconds": max_seconds},
                    "run_id": run.id, "run_status": run.meta["status"],
                    "run_termination_reason": run.meta.get("termination_reason"),
                    "ticks": run.meta["tick"], "source_fingerprint": run.meta["code_fingerprint"],
                    "harness_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                    "config": config.model_dump(), "config_hash": run.meta["config_hash"],
                    "provider": run.cognition.summary(), "decisions": decisions,
                    "tick_actions": tick_actions,
                    "provider_transcript_path": str(run.cognition.path),
                    "native_completion": completed,
                    "researcher_truth": "Kept separately in the run's world.json and frames; never in provider input."}
        artifact["elapsed_seconds"] = artifact["elapsed_before_persistence_seconds"]
        result_path = run.directory / "bounded-e2e-result.json"
        store.write_json(result_path, artifact)
        artifact["elapsed_seconds"] = time.monotonic() - started
        artifact["elapsed_includes_persistence"] = True
        if artifact["elapsed_seconds"] > max_seconds:
            artifact.update(outcome="FAILURE", reason="wall_budget_overrun",
                            prior_reason=reason)
            # Persistence is synchronous; an OS-stalled write cannot be cancelled
            # in-process. Record the observed overrun rather than claiming a bound.
            store.write_json(result_path, artifact)
    return artifact


def available_ram_gb():
    data = ctypes.create_string_buffer(64)
    ctypes.c_ulong.from_buffer(data).value = 64
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(data):
        raise OSError("Could not measure available RAM")
    return ctypes.c_ulonglong.from_buffer(data, 16).value / 1073741824


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--allow-local-model", action="store_true")
    args = parser.parse_args()
    config = fixed_config()
    if not (args.execute and args.allow_local_model):
        print(json.dumps({"status": "preview_only", "fixture": str(FIXTURE),
                          "limits": [MAX_TICKS, MAX_REQUESTS, MAX_SECONDS]}))
        return
    endpoint = urlparse(os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434"))
    if endpoint.scheme != "http" or endpoint.hostname not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("Only the local Ollama endpoint is permitted")
    if available_ram_gb() < 4:
        raise RuntimeError("At least 4 GB available RAM is required before live inference")
    root = ROOT / ".local" / "llm-e2e-acceptance" / uuid4().hex
    artifact = asyncio.run(run_bounded(config, root))
    print(json.dumps({"outcome": artifact["outcome"], "reason": artifact["reason"],
                      "result": str(root / "runs" / artifact["run_id"] / "bounded-e2e-result.json")}))


if __name__ == "__main__":
    main()
