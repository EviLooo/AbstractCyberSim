# Saved environments and experiment storage

Normal environments and experiment runs have separate evidence folders and
separate history lists. A shared SQLite index locates a run by its existing ID;
moving its folder does not change its replay, configuration, or export URL.

```text
artifacts/
  index.sqlite                     shared lookup index
  runs/<run-id>/                   normal environment and its complete history
  batches/<experiment-id>/
    queue.json                     experiment plan, tests, jobs, and attempts
    control.json
    tests/<test-storage-key>/
      runs/<run-id>/               one test's environment and complete history
  migrations/<migration-id>/
    index-before.sqlite            backup of the original lookup index
    manifest.json                  checked move list and completion status
```

The test storage key is the first 24 hex characters of SHA-256 over the JSON
test ID, using the existing `digest` helper. Human test names and imported test
IDs are never used directly as filesystem paths. Older queues without test IDs
keep their environments under `batches/<experiment-id>/runs/<run-id>/`.

`Store.location` determines the directory from ownership metadata. Batch execution
passes ownership to `Run` before creating its engine or provider logs. Normal
creation still uses `runs/<run-id>/`. This avoids a temporary normal environment
or logger pointing at the wrong directory while an experiment starts.

The normal Run history and Recent environments menu show standalone environments.
The experiment's Results & history view retains all of its test environments and
attempts. Direct replay links can open either kind of environment.

## Existing saved data

At service startup, before run recovery, the migration reads saved experiment
queues and matches all recorded attempts to their run IDs. This also repairs
ownership missing from older run metadata. It checks every destination before
changing anything, backs up SQLite, and renames whole evidence directories within
the verified data root. It never merges or overwrites conflicting folders.
Configuration, frames, provider transcripts, logs, metrics, run IDs, and queue
attempt history are retained. Only ownership metadata needs updating.

Migration is repeatable and resumes after an interruption between a directory
move and index update. Completed stores need no further changes. For a custom
data directory, the same migration runs when its service is next started.
Run migration only while that store is idle; the server startup does this before
accepting requests. Keep the index backup together with its move manifest when
retaining an original storage snapshot.

## API scopes

- `GET /api/runs`: normal environments only.
- `GET /api/runs?scope=experiment`: experiment environments only.
- `GET /api/runs?scope=all`: all metadata for global replay and analysis.
- `GET /api/batches/<id>/runs`: only this experiment's environments.
- Add `?test_id=<id>` to the experiment endpoint to select one test.
- Existing `/api/runs/<run-id>/...` read and export endpoints are unchanged.

Internal `Store.list()` still defaults to all metadata, so frozen-study exports,
analysis, and recovery retain access to both kinds. The shared index is a lookup
mechanism; it does not combine the environment evidence folders or UI histories.
