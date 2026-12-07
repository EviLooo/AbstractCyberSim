"""SQLite indexes immutable configuration + JSON run evidence on disk."""
import csv
import hashlib
import io
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


class Store:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, metadata TEXT NOT NULL)")

    def connect(self):
        return sqlite3.connect(str(self.root / "index.sqlite"))

    @staticmethod
    def validate_run_id(run_id):
        if not re.fullmatch(r"[a-f0-9]{32}", run_id):
            raise KeyError("Invalid run ID")

    def contained_path(self, path):
        if not path.resolve().is_relative_to(self.root):
            raise ValueError('Run storage points outside its expected location')
        return path

    def location(self, metadata):
        """Ownership determines storage; test names/IDs never become raw paths."""
        self.validate_run_id(metadata['id'])
        batch_id = metadata.get('batch_id')
        if not batch_id:
            return self.contained_path(self.root/'runs'/metadata['id'])
        if not re.fullmatch(r'[a-f0-9]{32}', batch_id):
            raise ValueError('Invalid experiment ID in run metadata')
        parent = self.root/'batches'/batch_id
        if metadata.get('test_id') is not None:
            parent = parent/'tests'/digest(metadata['test_id'])[:24]
        return self.contained_path(parent/'runs'/metadata['id'])

    def path(self, run_id):
        self.validate_run_id(run_id)
        with self.connect() as db:
            row = db.execute('SELECT metadata FROM runs WHERE id=?', (run_id,)).fetchone()
        metadata = json.loads(row[0]) if row else {'id': run_id}
        directory = self.location(metadata)
        # Read compatibility for a legacy store before startup migration.
        legacy = self.contained_path(self.root/'runs'/run_id)
        return legacy if not directory.exists() and legacy.exists() else directory

    def write_json(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        temporary.replace(path)

    def update(self, metadata):
        with self.connect() as db:
            db.execute("INSERT INTO runs VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET metadata=excluded.metadata", (metadata["id"], json.dumps(metadata)))
        self.write_json(self.path(metadata["id"]) / "metadata.json", metadata)
        if getattr(self, "on_run_update", None):
            self.on_run_update(metadata)

    def get(self, run_id):
        self.validate_run_id(run_id)
        with self.connect() as db:
            row = db.execute("SELECT metadata FROM runs WHERE id=?", (run_id,)).fetchone()
        if row is None:
            raise KeyError("Run not found")
        return json.loads(row[0])

    def list(self, *, scope='all', batch_id=None, test_id=None):
        if scope not in ('all','standalone','experiment'):
            raise ValueError('Choose standalone, experiment, or all runs')
        with self.connect() as db:
            rows = db.execute("SELECT metadata FROM runs ORDER BY rowid DESC").fetchall()
        metadata = [json.loads(r[0]) for r in rows]
        return [m for m in metadata
                if (scope == 'all' or bool(m.get('batch_id')) == (scope == 'experiment'))
                and (batch_id is None or m.get('batch_id') == batch_id)
                and (test_id is None or m.get('test_id') == test_id)]

    def migrate_experiment_runs(self):
        from backend.app.storage_migration import migrate_experiment_runs
        return migrate_experiment_runs(self)

    def run_trash_path(self, run_id):
        return self.root / "trash" / "runs" / self.path(run_id).name

    def check_run_removal(self, run_id):
        metadata = self.get(run_id)
        if metadata.get("batch_id") or metadata.get("freeze_id"):
            raise ValueError("This run is part of an experiment or frozen study")
        for path in (self.root / "studies").glob("*/freeze.json"):
            study = json.loads(path.read_text(encoding="utf-8"))
            if any(world.get("source_run_id") == run_id for world in study.get("worlds", [])):
                raise ValueError("This run supplies evidence for a frozen study")
        return metadata

    def _run_locations(self, run_id):
        directory = self.path(run_id)
        destination = self.run_trash_path(run_id)
        root = self.root.resolve()
        for path in (directory, destination):
            if path.resolve() != root.joinpath(*path.relative_to(self.root).parts):
                raise ValueError("Run storage points outside its expected location")
        return directory, destination

    def move_run_to_trash(self, run_id):
        directory, destination = self._run_locations(run_id)
        if destination.exists():
            raise ValueError("A local trash folder already exists for this run")
        destination.parent.mkdir(parents=True, exist_ok=True)
        if directory.is_dir():
            directory.rename(destination)
        try:
            with self.connect() as db:
                db.execute("DELETE FROM runs WHERE id=?", (run_id,))
        except Exception:
            if destination.is_dir():
                destination.rename(directory)
            raise

    def backfill_gate_metrics(self):
        """Recompute additive gate counters from saved frames once per version."""
        from backend.app.evaluation import rejection_counts
        for metadata in self.list():
            existing = metadata.get("metrics")
            if not existing or existing.get("gate_metrics_version") == "1.0":
                continue
            paths = sorted((self.path(metadata["id"]) / "frames").glob("*.json"))
            frames = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
            if not frames or any("actions" not in frame for frame in frames):
                continue
            existing.update(rejection_counts(frames))
            self.update(metadata)

    def recover(self):
        self.backfill_gate_metrics()
        self.backfill_hierarchy_modes()
        for m in self.list():
            directory = self.path(m["id"])
            trashed = self.run_trash_path(m["id"])
            if not directory.exists() and trashed.is_dir():
                directory, trashed = self._run_locations(m["id"])
                trashed.rename(directory)
            if m["status"] not in ["completed", "stopped", "errored", "interrupted"]:
                self.interrupt(m['id'], 'service_restart')
        self.reconcile_accounting()

    def reconcile_accounting(self):
        from backend.app.accounting import receipt_summary, VERSION
        for meta in self.list():
            old = meta.get('metrics', {})
            if meta['status']=='running' or old.get('provider')!='openai' or 'cost_usd_known' not in old or old.get('accounting_version')==VERSION:
                continue
            receipt = receipt_summary(self.path(meta['id'])/'provider-transcripts.jsonl', old.get('calls', 0))
            if receipt is None:
                continue
            meta.setdefault('accounting_adjustments', []).append({'at':now(), 'version':VERSION,
                'previous_charged_tokens':old.get('charged_tokens'), 'charged_tokens':receipt['charged_tokens'],
                'previous_unknown_calls':old.get('unknown_usage_calls'), 'unknown_calls':receipt['unknown_usage_calls']})
            meta['metrics'].update(receipt)
            self.update(meta)

    def backfill_hierarchy_modes(self):
        """Enrich historical labels from saved config, without changing results."""
        for metadata in self.list():
            if metadata.get('architecture') != 'hierarchy' or metadata.get('hierarchy_mode'):
                continue
            path=self.path(metadata['id'])/'config.json'
            if not path.is_file():
                continue
            saved=json.loads(path.read_text(encoding='utf-8'))
            mode=saved.get('team',{}).get('hierarchy_mode','action_v1')
            if mode in ('action_v1','objectives_v2','pr4_v2'):
                metadata['hierarchy_mode']=mode
                self.update(metadata)

    def interrupt(self, run_id, reason):
        """Retain partial evidence and recompute terminal metrics without native state."""
        meta = self.get(run_id)
        directory = self.path(run_id)
        if (directory/'config.json').is_file() and (directory/'frames'/f"{meta['tick']:06d}.json").is_file():
            from backend.app.evaluation import metrics
            config = json.loads((directory/'config.json').read_text(encoding='utf-8'))
            frames = [self.frame(run_id, tick) for tick in range(meta['tick']+1)]
            usage = frames[-1].get('cognition', {})
            # A provider can fail after the last native frame; retain saved usage.
            usage = {key: meta.get('metrics', {}).get(key, value) for key,value in usage.items()}
            timing = dict(frames[-1].get('timing', {}))
            for field in ('execution_seconds','last_tick_seconds','timed_steps','last_step_completed'):
                if field in meta.get('metrics', {}):
                    timing[field] = meta['metrics'][field]
            usage.update(timing)
            meta['metrics'] = metrics(frames, usage, config['schedule']['max_ticks'], reason)
            actors = frames[-1].get('private_views', {})
            pending = {actor:view['native']['pending_action'] for actor,view in actors.items()
                       if view.get('native', {}).get('pending_action')}
            if pending and not (directory/'interrupted-actions.json').exists():
                self.write_json(directory/'interrupted-actions.json', {
                    'version':'1.0','tick':meta['tick'],'reason':reason,'actions':pending,
                    'access_resources':{actor:view['native'].get('access_resources') for actor,view in actors.items()},
                    'interpretation':'Saved unfinished actions have unknown outcomes; native state is not resumed.'})
        meta.update(status='interrupted', termination_reason=reason, updated_at=now())
        self.update(meta)
        self.event(run_id, {'type':'executor_interrupted','tick':meta['tick'],'reason':reason})
        return meta

    def save_frame(self, run_id, frame):
        self.write_json(self.path(run_id) / "frames" / f"{frame['tick']:06d}.json", frame)
        self.event(run_id, {"type": "frame", "tick": frame["tick"], "status": frame["status"]})

    def frame(self, run_id, tick=None):
        meta = self.get(run_id)
        if tick is None:
            tick = meta["tick"]
        if tick < 0 or tick > meta["tick"]:
            raise KeyError("Frame is not available")
        return json.loads((self.path(run_id) / "frames" / f"{tick:06d}.json").read_text(encoding="utf-8"))

    def event(self, run_id, event):
        event = dict(event, timestamp=now())
        with (self.path(run_id) / "events.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")

    def events(self, run_id, after=0):
        self.get(run_id)
        file = self.path(run_id) / "events.jsonl"
        if not file.exists():
            return {"cursor": 0, "items": []}
        rows = file.read_text(encoding="utf-8").splitlines()
        end = min(len(rows), after + 200)
        return {"cursor": end, "items": [dict(json.loads(rows[i]), sequence=i + 1) for i in range(after, end)]}

    def csv(self, metadata=None):
        output = io.StringIO()
        fields = ["id", "name", "status", "architecture", "workers", "world_id", "purpose", "manual_intervention", "tick", "termination_reason", "success", "execution_seconds", "last_tick_seconds", "cost_usd", "cost_usd_known", "unknown_cost_calls", "token_allowance", "budget_extended", "charged_tokens", "invalid_actions", "duplicate_actions", "message_delivered", "message_dropped", "mission_formula_version", "mission_hold_ticks", "mission_best_hold_ticks", "mission_resets", "objective_resets", "mission_deadline_tick", "scripted_policy", "decision_formula_version", "multiple_candidate_decisions", "changed_state_decisions", "completed_failed_actions", "source_switches"]
        fields += ['organization_rejections','private_evidence_rejections','gate_rejections','decision_attempts','rejected_decisions_total','gate_metrics_version']
        fields += ['coordinator_reviews','delegated_objectives_issued','delegated_objectives_completed',
                   'delegated_objectives_blocked','delegated_objectives_expired','delegated_objectives_exhausted']
        fields += ['coordinator_protocol_errors','worker_objective_protocol_errors']
        fields += ['delegated_objectives_completion_claimed','delegated_objectives_cancelled']
        fields += ['hierarchy_mode','organization_version','upstream_pr_head']
        fields += ['profile','freeze_id','split','causal_world_hash','batch_id','job_id','attempt_id',
                   'research_formula_version','restricted_completion_ticks','completion_censored',
                   'admitted_access_attempts','completed_access_attempts','partial_access_attempts',
                   'failed_access_attempts','completed_probes','completed_inspections',
                   'unchanged_repeated_access_attempts','comparable_duplicate_admissions',
                   'worker_wait_ticks','recipient_copy_bytes_created','recipient_copy_bytes_delivered',
                   'assignment_copies','claim_copies','report_copies','peer_evidence_uses',
                   'stale_evidence_uses','conflicting_evidence_records','contradicting_refresh_records',
                   'access_method_changes','access_source_changes',
                   'mean_evidence_age_at_admission','observed_access_losses',
                   'unknown_usage_calls','provider_failures','provider_refusals','per_actor_usage',
                   'recovery_records','compatibility_recovery_records']
        writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for meta in self.list() if metadata is None else metadata:
            values = dict(meta, **meta.get("metrics", {}))
            writer.writerow({k:json.dumps(v,sort_keys=True) if isinstance(v,(dict,list)) else v for k,v in values.items()})
        return output.getvalue()
