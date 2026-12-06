"""One two-worker hierarchy software pilot. Preview unless both flags are set.

Uses real Run gates and serial Cognition calls. No episodes, model downloads or
provider calls run on import. Total deadline is best effort, not OS enforced.
"""
import argparse
import asyncio
import copy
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

from backend.app.policies import key
from backend.app.runs import Run, TERMINAL
from backend.app.storage import Store, now
from packages.contracts.models import EpisodeConfig
from tools.run_bounded_llm_e2e import (CappedCognition, _force_kill_engine,
    available_ram_gb, fixed_config, native_completion, transcript_rows)
from tools.pilot_watchdog import supervise

MAX_TICKS = 8
MAX_REQUESTS = 12
MAX_SECONDS = 900
TEAM_TOKENS = 60000
PILOT_NUM_CTX = 24576


def pilot_config():
    data = fixed_config().model_dump()
    data["name"] = "Bounded local Qwen two-worker hierarchy pilot"
    data["team"].update(architecture="hierarchy", workers=2)
    data["cognition"]["max_team_tokens"] = TEAM_TOKENS
    data["cognition"]["ollama_num_ctx"] = PILOT_NUM_CTX
    return EpisodeConfig.model_validate(data)


class PilotCognition(CappedCognition):
    """Keep validated role outputs and their actual private input for lineage."""
    def __init__(self, config, path):
        super().__init__(config, path, limit=MAX_REQUESTS)
        self.tick = 0
        self.decisions = []

    async def complete(self, role, actor, view, schema, fallback):
        deadline = time.monotonic() + self.config.timeout_seconds
        if self.execution_deadline is not None:
            deadline = min(deadline, self.execution_deadline)
        # httpx timeouts limit network inactivity, not total request duration.
        # This cooperative absolute limit is backed by the parent job watchdog.
        async with asyncio.timeout_at(deadline):
            return await super().complete(role, actor, view, schema, fallback)

    async def worker(self, actor, view, preferred):
        result = await super().worker(actor, view, preferred)
        self.decisions.append({"role": "worker", "actor": actor, "tick": self.tick,
            "validation": "passed", "input": copy.deepcopy(view), "proposal": result})
        return result

    async def coordinator(self, view, default):
        result = await super().coordinator(view, default)
        self.decisions.append({"role": "coordinator", "actor": "Coordinator", "tick": self.tick,
            "validation": "passed", "input": copy.deepcopy(view), "assignments": result})
        return result


def admitted_sources(frame, decisions):
    """Link native admission to a validated worker and delivered model task."""
    result = {}
    for action in frame.get("actions", []):
        if not action.get("valid") or not action.get("submitted") or action.get("rejection"):
            continue
        actor, proposal = action["actor"], action["proposal"]
        if proposal["action"] == "Sleep":
            continue
        worker = next((d for d in reversed(decisions) if d["role"] == "worker"
            and d["actor"] == actor and d["tick"] == frame["tick"] and d["proposal"] == proposal), None)
        if worker is None:
            continue
        delivered = next((m for m in reversed(worker["input"].get("inbox", []))
            if m["kind"] == "assignment" and m["sender"] == "Coordinator"
            and m["recipient"] == actor and m["status"] == "delivered"
            and m["created_tick"] < m["resolved_tick"] <= frame["tick"]
            and key(m["payload"]["proposal"]) == key(proposal)), None)
        if delivered is None:
            continue
        coordinator = next((d for d in reversed(decisions) if d["role"] == "coordinator"
            and d["tick"] == delivered["created_tick"] and actor in d["assignments"]
            and key(d["assignments"][actor]["proposal"]) == key(proposal)), None)
        if coordinator is None:
            continue
        result[(actor, action["started_tick"])] = {
            "tick": frame["tick"], "proposal": proposal, "decision": worker,
            "admission": action, "coordinator_decision": coordinator,
            "delivered_assignment": delivered}
    return result


async def run_pilot(config, root, *, max_seconds=MAX_SECONDS):
    started = time.monotonic()
    deadline = started + max_seconds
    reserve = min(10, max_seconds / 3)
    execution_deadline, cleanup_deadline = deadline - 2 * reserve, deadline - reserve
    if config.model_dump() != pilot_config().model_dump():
        raise ValueError("Only the reviewed two-worker hierarchy configuration is permitted")
    store = Store(Path(root))
    run = Run(config, store)
    run.cognition = PilotCognition(config.cognition, run.directory / "provider-transcripts.jsonl")
    run.cognition.execution_deadline = execution_deadline
    outcome, reason, error = "INCONCLUSIVE", "tick_limit", None
    submissions, cycles, ticks = {}, {}, []
    cleanup = "not_started"
    try:
        async with asyncio.timeout_at(execution_deadline):
            await run.initialize()
            for _ in range(MAX_TICKS):
                if run.meta["status"] in TERMINAL:
                    reason = run.meta.get("termination_reason") or "run_closed"
                    break
                if run.cognition.calls >= MAX_REQUESTS and not any(
                        m.view.get("pending_action") for m in run.memory.values()):
                    reason = "provider_request_limit"
                    break
                run.cognition.tick = run.meta["tick"] + 1
                prior_tick = run.meta["tick"]
                await run.advance()
                if run.meta["tick"] == prior_tick:
                    reason = run.meta.get("termination_reason") or "no_tick_completed"
                    break
                frame = run.frames[-1]
                ticks.append({"tick": frame["tick"], "actions": frame["actions"],
                              "delivery_events": frame.get("delivery_events", [])})
                submissions.update(admitted_sources(frame, run.cognition.decisions))
                for actor in run.actors:
                    actor_frame = dict(frame, actions=[a for a in frame["actions"] if a["actor"] == actor])
                    completed = native_completion(actor_frame, submissions)
                    if completed and actor not in cycles:
                        source = submissions[(actor, completed["native_action"]["started_tick"])]
                        cycles[actor] = dict(completed, coordinator_decision=source["coordinator_decision"],
                                            delivered_assignment=source["delivered_assignment"])
                if set(run.actors) <= set(cycles):
                    outcome, reason = "SUCCESS", "both_workers_completed_coordinator_tasks"
                    break
            if run.cognition.cap_reached:
                reason = "provider_request_limit"
            elif run.cognition.deadline_reached:
                reason = "wall_time_limit"
            elif run.meta["status"] in TERMINAL and outcome != "SUCCESS":
                reason = run.meta.get("termination_reason") or reason
    except TimeoutError as exc:
        if time.monotonic() >= execution_deadline or run.cognition.deadline_reached:
            reason = "wall_time_limit"
        else:
            outcome, reason, error = "FAILURE", "runtime_timeout", str(exc)
    except asyncio.CancelledError:
        reason = "cancelled"
        raise
    except Exception as exc:
        outcome, reason, error = "FAILURE", "technical_error", f"{type(exc).__name__}: {exc}"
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
            outcome, reason = "FAILURE", "cleanup_error"
        if reason not in ("both_workers_completed_coordinator_tasks", "tick_limit",
                          "provider_request_limit", "wall_time_limit", "cancelled",
                          "mission_success", "native_done", "access_lost"):
            outcome = "FAILURE"
        # Complete provider responses remain in the original transcript. The
        # compact artifact includes final content only, never hidden thinking.
        responses = [{"role": r["role"], "actor": r["actor"], "input": r["input"],
            "raw_final_content": r.get("response", {}).get("message", {}).get("content"),
            "error_type": r.get("error_type"), "error": r.get("error"), "think": r.get("think"),
            "latency_seconds": r.get("latency_seconds"),
            "prompt_tokens": r.get("response", {}).get("prompt_eval_count"),
            "output_tokens": r.get("response", {}).get("eval_count")}
            for r in transcript_rows(run.cognition.path)]
        artifact = {"outcome": outcome, "reason": reason, "error": error,
            "purpose": "software integration only; not mission or scientific qualification",
            "run_id": run.id, "ended_at": now(), "config": config.model_dump(),
            "source_fingerprint": run.meta["code_fingerprint"],
            "harness_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "limits": {"ticks": MAX_TICKS, "requests": MAX_REQUESTS, "team_tokens": TEAM_TOKENS,
                       "wall_seconds_best_effort": max_seconds},
            "execution_budget_seconds": execution_deadline - started,
            "cleanup_status": cleanup, "ticks": run.meta["tick"], "tick_records": ticks,
            "provider": run.cognition.summary(), "responses": responses,
            "validated_decisions": run.cognition.decisions, "completed_cycles": cycles,
            "provider_transcript": str(run.cognition.path),
            "researcher_truth": "Separate world.json, qualification.json and frames; never given to cognition",
            "elapsed_before_persistence_seconds": time.monotonic() - started}
        path = run.directory / "hierarchy-pilot-result.json"
        store.write_json(path, artifact)
        artifact["elapsed_including_persistence_seconds"] = time.monotonic() - started
        if artifact["elapsed_including_persistence_seconds"] > max_seconds:
            artifact.update(outcome="FAILURE", prior_reason=reason, reason="wall_budget_overrun")
            store.write_json(path, artifact)
    return artifact


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--allow-local-model", action="store_true")
    parser.add_argument("--keep-awake", action="store_true",
                        help="Opt in to a temporary system-required request during this pilot; respects user sleep")
    parser.add_argument("--supervised-root", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    config = pilot_config()
    if not (args.execute and args.allow_local_model):
        print(json.dumps({"status": "preview_only", "config": config.model_dump(),
                          "limits": {"ticks": MAX_TICKS, "requests": MAX_REQUESTS, "seconds": MAX_SECONDS}}))
        return
    endpoint = urlparse(os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434"))
    if endpoint.scheme != "http" or endpoint.hostname not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("Only local Ollama is permitted")
    if available_ram_gb() < 5:
        raise RuntimeError("At least 5 GB available RAM is required for the explicit 24576 context pilot")
    if args.supervised_root is None:
        root = ROOT / ".local/hierarchy-llm-pilot" / uuid4().hex
        record = supervise([sys.executable, "-B", str(Path(__file__).resolve()),
            "--execute", "--allow-local-model", "--supervised-root", str(root)], root,
            keep_awake=args.keep_awake)
        print(json.dumps(dict(record, evidence_root=str(root))))
        return
    if sys.stdin.readline().strip() != "GO":
        raise RuntimeError("Supervisor did not authorize child execution")
    root = args.supervised_root
    result = asyncio.run(run_pilot(config, root))
    print(json.dumps({"outcome": result["outcome"], "reason": result["reason"],
        "result": str(root / "runs" / result["run_id"] / "hierarchy-pilot-result.json")}))


if __name__ == "__main__":
    main()
