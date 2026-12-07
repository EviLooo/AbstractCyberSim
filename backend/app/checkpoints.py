"""Authenticated local checkpoints of both interpreters at completed tick boundaries."""
import copy
import hashlib
import hmac
import json
import os
import pickle
import shutil

from backend.app.storage import now


def execution_fingerprint():
    """Provider and prompt updates do not alter serialized execution objects."""
    from backend.app.settings import ROOT
    files = []
    for folder in ("backend", "packages", "engine"):
        files.extend(path for path in (ROOT / folder).rglob("*")
                     if path.is_file() and path.suffix in {".py", ".json", ".lock"}
                     and path != ROOT / "backend/app/providers.py")
    content = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
               for path in sorted(files)}
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


def checkpoint_key(store):
    path = store.root / ".checkpoint-key"
    try:
        with path.open("xb") as output:
            output.write(os.urandom(32))
    except FileExistsError:
        pass
    return path.read_bytes()


def signature(store, manifest):
    body = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
    return hmac.new(checkpoint_key(store), body, hashlib.sha256).hexdigest()


def read_checkpoint(store, directory, tick):
    checkpoint = directory / "checkpoints" / f"{tick:06d}"
    if not (checkpoint / "manifest.json").is_file():
        raise ValueError("No complete checkpoint exists at this tick")
    manifest = json.loads((checkpoint / "manifest.json").read_text(encoding="utf-8"))
    signed = manifest.pop("signature", "")
    if not hmac.compare_digest(signed, signature(store, manifest)):
        raise ValueError("Checkpoint authentication failed")
    if set(manifest["files"]) != {"engine.bin", "service.bin"}:
        raise ValueError("Checkpoint members are incomplete")
    for name, expected in manifest["files"].items():
        if name not in {"engine.bin", "service.bin"}:
            raise ValueError("Invalid checkpoint member")
        if hashlib.sha256((checkpoint / name).read_bytes()).hexdigest() != expected:
            raise ValueError("Checkpoint is incomplete or corrupted")
    return checkpoint, manifest


class CheckpointRun:
    async def save_checkpoint(self):
        tick = self.meta["tick"]
        directory = self.directory / "checkpoints" / f"{tick:06d}"
        directory.mkdir(parents=True, exist_ok=True)
        await self.engine.call("checkpoint", path=str(directory / "engine.bin"))
        excluded = {"lock", "task", "store", "engine", "cognition", "frames",
                    "directory", "id", "pause_requested", "stop_requested"}
        state = {key: value for key, value in self.__dict__.items() if key not in excluded}
        cognition = {key: value for key, value in self.cognition.__dict__.items()
                     if key not in {"path", "config", "_budget_lock", "_reserved_tokens"}}
        temporary = directory / "service.tmp"
        temporary.write_bytes(pickle.dumps({"state": state, "cognition": cognition}))
        temporary.replace(directory / "service.bin")
        manifest = {"version": 1, "run_id": self.id, "tick": tick,
                    "code_fingerprint": self.meta["code_fingerprint"],
                    "execution_fingerprint": execution_fingerprint(),
                    "config_hash": self.meta["config_hash"],
                    "files": {name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
                              for name in ("engine.bin", "service.bin")}}
        manifest["signature"] = signature(self.store, manifest)
        self.store.write_json(directory / "manifest.json", manifest)
        self.meta["checkpoint_tick"] = tick
        self.store.update(self.meta)

    async def restore_checkpoint(self, parent, tick):
        same_run = self.id == parent["id"]
        source = self.store.path(parent["id"])
        owner = parent
        checkpoint_root = source
        while not (checkpoint_root / "checkpoints" / f"{tick:06d}" / "manifest.json").is_file():
            if not owner.get("parent_run_id") or tick > owner["parent_tick"]:
                break
            owner = self.store.get(owner["parent_run_id"])
            checkpoint_root = self.store.path(owner["id"])
        checkpoint, manifest = read_checkpoint(self.store, checkpoint_root, tick)
        if manifest["version"] != 1 or manifest["run_id"] != owner["id"] or manifest["tick"] != tick:
            raise ValueError("Checkpoint identity differs from the requested run")
        if manifest.get("execution_fingerprint") not in {
            execution_fingerprint(),
            # Receipt reconciliation and live refresh; native layout unchanged.
            "79f778b97b047bd0dea7719a7b4ad16c6e883098cba6d5ba5464d7c3749fe908",
            # Budget extension metadata only; native snapshot layout unchanged.
            "677943d774a3b90176909a86afb7642af252db27d6cf3db702d83aeb37b64a5b",
            # Same-state UTF-8 resume implementation before in-place continuation.
            "1752fb14119e79ade6ecdff4f10439226107d95a75c31b1ea9c2f208ac4d043d",
            # Explicit UTF-8 reads only; checkpoint state layout is unchanged.
            "3193e81c5515003d74da53a944f38199935a74ceb34012a7f0097cdc046fe451",
            # Timing/cost observation only; native state and decisions unchanged.
            "aef7a53d16110e2df3b842ec584e6013180051859f11aca073375f3aa99a7cf1",
            "333ddb59b9a5788caa69b18c0d8afd6e22e90db1a9c924c6b910df5089635149",
            "fd5e414bae1aa8b688c4e028041b85a5236682677d89489141f213f8aba45116",
            "556fe9cc9e4f3abea2f786448e5b74703f7286354de0eb1fbcb9bb6aa7cbb426",
            # Reviewed objective 2.0 snapshot: native state and serialized task
            # layout unchanged; 2.1 adds explicit rules and bounded recovery.
            "5c9d77a1ac91b9a68750aaf0d58bbb7d0ec9daddc2c69e80c3191999bf18dac6",
            # Reviewed local 2.1 before adding the modular PR #4 controller.
            # Existing controller/native state layouts are unchanged.
            "59b4f6eed0eef37b5da9257a717b1baa05956bea376c161713777fea3e48da6a",
            # Per-test queue/UI control changes do not alter Run/native state.
            "c4126d393211bceba8da805ebcee231aee6007f57569f32719f9c51a90e10402",
        }:
            raise ValueError("Checkpoint requires compatible engine, memory and execution code")
        if manifest["config_hash"] != parent["config_hash"]:
            raise ValueError("Checkpoint configuration differs")
        payload = pickle.loads((checkpoint / "service.bin").read_bytes())
        from packages.contracts.models import EpisodeConfig
        saved_config = EpisodeConfig.model_validate(payload["state"]["config"].model_dump())
        if saved_config != self.config:
            raise ValueError("Checkpoint configuration differs")
        if payload["state"]["meta"].get("termination_reason"):
            raise ValueError("The mission already ended at this checkpoint. Choose an earlier tick")
        self.timing = None
        identity = copy.deepcopy(self.meta)
        for key, value in payload["state"].items():
            if key not in {"meta", "config"}:
                setattr(self, key, value)
        self.meta.update(payload["state"]["meta"])
        for key in ("id", "created_at", "code_fingerprint"):
            self.meta[key] = identity[key]
        for key in (("error", "error_type") if same_run else ("error", "error_type", "batch_id", "test_id", "freeze_id")):
            self.meta.pop(key, None)
        self.meta.update(status="paused", termination_reason=None, updated_at=now(),
                         parent_run_id=parent["id"], parent_tick=tick,
                         checkpoint_tick=tick, resumed=True)
        if same_run:
            for key in ('batch_id','test_id','job_id','attempt_id','freeze_id','pair_key','replicate','organization_id','organization_name','test_name','token_allowance','budget_extension_history'):
                if key in parent:
                    self.meta[key] = parent[key]
            self.meta.pop('parent_run_id', None)
            self.meta.pop('parent_tick', None)
            self.meta['resumed_from_tick'] = tick
            self.meta['resume_history'] = list(parent.get('resume_history', [])) + [{'tick':tick, 'at':now(), 'previous_status':parent['status'], 'previous_reason':parent.get('termination_reason')}]
        hierarchy = getattr(self.organization, "objectives", None)
        if hierarchy:
            self.meta['parent_organization_version'] = self.meta.get('organization_version')
            self.meta['organization_version'] = hierarchy.VERSION
        current_prompts = self.cognition.prompt_hashes
        self.cognition.cost_tracking = payload["cognition"].get("cost_tracking", False)
        self.cognition.__dict__.update(payload["cognition"])
        self.cognition.prompt_hashes = current_prompts
        self.apply_token_allowance(parent.get("token_allowance", self.config.cognition.max_team_tokens))
        # Incurred usage after the chosen checkpoint is still real expenditure.
        parent_usage = dict(parent.get("metrics", {}))
        reconciled = None
        if same_run and self.cognition.cost_tracking and self.cognition.config.provider=='openai':
            from backend.app.accounting import receipt_summary
            reconciled = receipt_summary(source/'provider-transcripts.jsonl', parent_usage.get('calls', 0))
            if reconciled is not None:
                parent_usage.update(reconciled)
        for attribute, field in (("used", "charged_tokens"), ("calls", "calls"),
                                 ("unknown_usage", "unknown_usage_calls"),
                                 ("failures", "provider_failures"), ("refusals", "provider_refusals")):
            setattr(self.cognition, attribute,
                    parent_usage.get(field, 0) if reconciled is not None else max(getattr(self.cognition, attribute), parent_usage.get(field, 0)))
        if parent_usage.get("per_actor_usage"):
            self.cognition.actor_usage = copy.deepcopy(parent_usage["per_actor_usage"])
        # A resumed run inherits all costs already incurred, including the failed step.
        if self.cognition.cost_tracking:
            self.cognition.cost_usd = parent_usage.get('cost_usd_known', self.cognition.cost_usd)
            self.cognition.unknown_cost_calls = parent_usage.get('unknown_cost_calls', self.cognition.unknown_cost_calls)
            self.meta['inherited_cost_usd_known'] = self.cognition.cost_usd
        if self.timing is not None:
            for field in ('execution_seconds','last_tick_seconds','timed_steps','last_step_completed'):
                if field in parent_usage:
                    self.timing[field] = parent_usage[field]
        self.meta["inherited_tokens"] = self.cognition.used
        self.frames = []
        for number in range(tick + 1):
            frame = self.store.frame(parent["id"], number)
            self.frames.append(frame)
            if not same_run:
                self.store.save_frame(self.id, frame)
        for name in ("world.json", "manifest.json", "qualification.json", "config.json"):
            if not same_run and (source / name).is_file():
                shutil.copy2(source / name, self.directory / name)
        manifest_path = self.directory / "manifest.json"
        if manifest_path.is_file():
            branch_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            branch_manifest.update(
                code_fingerprint=self.meta["code_fingerprint"],
                prompt_hashes=self.cognition.prompt_hashes,
                **({"resumed_from_tick":tick} if same_run else {"parent_run_id":parent["id"], "parent_tick":tick}))
            if hierarchy:
                branch_manifest.setdefault('organization', {}).update(version=hierarchy.VERSION)
            self.store.write_json(manifest_path, branch_manifest)
        await self.engine.start()
        await self.engine.call("restore_checkpoint", path=str(checkpoint / "engine.bin"))
        from backend.app.evaluation import metrics
        self.meta["metrics"] = metrics(self.frames, dict(self.cognition.summary(), **(self.timing or {})),
                                       self.config.schedule.max_ticks, None)
        self.frames[-1].update(status="paused", cognition=self.cognition.summary())
        self.store.save_frame(self.id, self.frames[-1])
        self.store.update(self.meta)
        if not same_run:
            await self.save_checkpoint()
        self.store.write_json(self.directory / "resume.json", {
            "parent_run_id": parent["id"], "parent_tick": tick,
            "inherited_tokens": self.cognition.used,
            "code_fingerprint": self.meta["code_fingerprint"]})
        self.store.event(self.id, {"type": "checkpoint_resumed",
            "parent_run_id": parent["id"], "parent_tick": tick,
            "inherited_tokens": self.cognition.used})
        return self.meta
