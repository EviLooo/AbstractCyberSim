"""Idempotent ownership repair and checked moves of legacy experiment evidence.

Run while the store is idle (API startup, before recovery). Original SQLite state
and a move manifest are retained. Files are renamed, never merged or overwritten.
"""
import json
import re
import sqlite3
import uuid

from backend.app.storage import now


def migrate_experiment_runs(store):
    indexed = {m['id']: m for m in store.list()}
    owners = {}
    for path in sorted((store.root/'batches').glob('*/queue.json')):
        batch_id = path.parent.name
        if not re.fullmatch(r'[a-f0-9]{32}', batch_id):
            continue
        store.contained_path(path)
        queue = json.loads(path.read_text(encoding='utf-8'))
        for job in queue['jobs']:
            for attempt in job['attempts']:
                run_id = attempt['run_id']
                store.validate_run_id(run_id)
                owner = dict(batch_id=batch_id, job_id=job['job_id'], attempt_id=attempt['id'])
                for field in ('test_id','test_name','organization_id','organization_name','pair_key','replicate'):
                    if field in job:
                        owner[field] = job[field]
                if run_id in owners and owners[run_id] != owner:
                    raise ValueError('A saved run is claimed by multiple experiment attempts')
                owners[run_id] = owner

    # Recover ownership even if a crash happened before SQLite was updated.
    for run_id in owners.keys() - indexed.keys():
        legacy = store.contained_path(store.root/'runs'/run_id/'metadata.json')
        expected = store.location({'id': run_id, **owners[run_id]})/'metadata.json'
        metadata_file = legacy if legacy.is_file() else expected
        if metadata_file.is_file():
            metadata = json.loads(metadata_file.read_text(encoding='utf-8'))
            if metadata.get('id') != run_id:
                raise ValueError('Saved run folder and metadata ID disagree')
            indexed[run_id] = metadata

    operations = []
    # Preflight all ownership and destination conflicts before changing anything.
    for run_id, original in indexed.items():
        owner = owners.get(run_id, {})
        if original.get('batch_id') and owner and original['batch_id'] != owner['batch_id']:
            raise ValueError('Saved run ownership conflicts with its experiment queue')
        updated = {**original, **owner}
        destination = store.location(updated)
        current = store.location(original)
        legacy = store.contained_path(store.root/'runs'/run_id)
        sources = [p for p in dict.fromkeys((legacy,current)) if p != destination and p.exists()]
        if len(sources) > 1 or sources and destination.exists():
            raise ValueError(f'Conflicting saved folders for run {run_id}; no files were overwritten')
        if sources and (not sources[0].is_dir() or sources[0].is_symlink()):
            raise ValueError('Expected an ordinary saved-run directory')
        if sources or updated != original:
            operations.append((sources[0] if sources else None, destination, updated))

    if not operations:
        return {'moved': 0, 'repaired': 0, 'manifest': None}
    migration_id = uuid.uuid4().hex
    archive = store.contained_path(store.root/'migrations'/migration_id)
    archive.mkdir(parents=True, exist_ok=False)
    with store.connect() as source, sqlite3.connect(archive/'index-before.sqlite') as backup:
        source.backup(backup)
    manifest = {'version': 'experiment_storage_v1', 'created_at': now(), 'status': 'in_progress',
                'moves': [{'run_id': meta['id'], 'source': src.relative_to(store.root).as_posix() if src else None,
                           'destination': dst.relative_to(store.root).as_posix(), 'done': False}
                          for src,dst,meta in operations]}
    manifest_path = archive/'manifest.json'
    store.write_json(manifest_path, manifest)
    for index, (source,destination,metadata) in enumerate(operations):
        # Resolve both absolute targets inside the verified store before moving.
        store.contained_path(destination)
        if source is not None:
            store.contained_path(source)
            destination.parent.mkdir(parents=True, exist_ok=True)
            source.rename(destination)
        store.update(metadata)
        manifest['moves'][index]['done'] = True
        store.write_json(manifest_path, manifest)
    manifest.update(status='completed', completed_at=now())
    store.write_json(manifest_path, manifest)
    return {'moved': sum(src is not None for src,_,_ in operations),
            'repaired': len(operations), 'manifest': str(manifest_path)}
