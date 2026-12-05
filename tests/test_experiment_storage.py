"""Storage segregation and migration preserve evidence and stable run IDs."""
import asyncio
import hashlib
import json
import sqlite3

import httpx
import pytest

from backend.app.api import create_app
from backend.app.runs import Run
from backend.app.storage import Store, digest
from packages.contracts.models import EpisodeConfig


def legacy_run(store, run_id, **ownership):
    meta = {'id':run_id, 'status':'completed', 'tick':0, 'name':'Saved run', **ownership}
    directory = store.root/'runs'/run_id
    store.write_json(directory/'metadata.json', meta)
    store.write_json(directory/'config.json', {'name':'Original configuration'})
    store.write_json(directory/'frames'/'000000.json', {'tick':0,'status':'completed'})
    (directory/'provider-transcripts.jsonl').write_text('original provider records\n',encoding='utf-8')
    with store.connect() as db:
        db.execute('INSERT INTO runs VALUES (?,?)', (run_id,json.dumps(meta)))
    return directory


def queue(store, batch_id, run_id, test_id='test-one'):
    state = {'id':batch_id,'name':'Saved experiment','status':'completed',
             'jobs':[{'job_id':'job-one','test_id':test_id,'test_name':'Original test',
                'pair_key':'paired','replicate':0,'status':'completed',
                'attempts':[{'id':'attempt-one','run_id':run_id,'status':'completed'}]}]}
    store.write_json(store.root/'batches'/batch_id/'queue.json',state)
    return state


def evidence(directory):
    return {p.relative_to(directory).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in directory.rglob('*') if p.is_file() and p.name!='metadata.json'}


def test_migration_moves_existing_experiment_runs_and_keeps_normal_environments(tmp_path):
    store=Store(tmp_path)
    normal,experiment,batch='a'*32,'b'*32,'c'*32
    normal_dir=legacy_run(store,normal)
    old=legacy_run(store,experiment,batch_id=batch)
    state=queue(store,batch,experiment)
    before=evidence(old)
    report=store.migrate_experiment_runs()
    expected=tmp_path/'batches'/batch/'tests'/digest('test-one')[:24]/'runs'/experiment
    assert report['moved']==1 and not old.exists()
    assert store.path(experiment)==expected and expected.is_dir()
    assert store.path(normal)==normal_dir and normal_dir.is_dir()
    assert evidence(expected)==before
    assert store.get(experiment)['test_id']=='test-one'
    assert store.frame(experiment)=={'tick':0,'status':'completed'}
    assert json.loads((tmp_path/'batches'/batch/'queue.json').read_text())==state
    assert [r['id'] for r in store.list(scope='standalone')]==[normal]
    assert [r['id'] for r in store.list(scope='experiment',batch_id=batch,test_id='test-one')]==[experiment]
    assert store.migrate_experiment_runs()=={'moved':0,'repaired':0,'manifest':None}
    archive=next((tmp_path/'migrations').iterdir())
    assert json.loads((archive/'manifest.json').read_text())['status']=='completed'
    with sqlite3.connect(archive/'index-before.sqlite') as backup:
        assert backup.execute('SELECT COUNT(*) FROM runs').fetchone()[0]==2
    assert Store(tmp_path).path(experiment)==expected


def test_migration_repairs_missing_ownership_from_queue_and_recovers_missing_index(tmp_path):
    store=Store(tmp_path)
    run_id,batch='a'*32,'b'*32
    legacy_run(store,run_id)
    queue(store,batch,run_id,'../unsafe test name')
    with store.connect() as db:
        db.execute('DELETE FROM runs WHERE id=?',(run_id,))
    store.migrate_experiment_runs()
    assert store.get(run_id)['batch_id']==batch
    assert store.path(run_id).is_relative_to(tmp_path/'batches'/batch/'tests')
    assert '../unsafe' not in store.path(run_id).as_posix()
    assert not store.list(scope='standalone')


def test_conflicting_destinations_are_not_overwritten(tmp_path):
    store=Store(tmp_path)
    run_id,batch='a'*32,'b'*32
    old=legacy_run(store,run_id,batch_id=batch)
    queue(store,batch,run_id)
    expected=store.location({'id':run_id,'batch_id':batch,'test_id':'test-one'})
    expected.mkdir(parents=True)
    (expected/'keep.txt').write_text('do not overwrite')
    before=evidence(old)
    with pytest.raises(ValueError,match='Conflicting saved folders'):
        store.migrate_experiment_runs()
    assert evidence(old)==before and (expected/'keep.txt').read_text()=='do not overwrite'


def test_migration_resumes_after_a_move_before_the_index_update(tmp_path,monkeypatch):
    store=Store(tmp_path)
    run_id,batch='a'*32,'b'*32
    old=legacy_run(store,run_id)
    queue(store,batch,run_id)
    before=evidence(old)
    update=store.update
    def fail_once(metadata):
        raise RuntimeError('Simulated interruption after the move')
    monkeypatch.setattr(store,'update',fail_once)
    with pytest.raises(RuntimeError,match='Simulated interruption'):
        store.migrate_experiment_runs()
    monkeypatch.setattr(store,'update',update)
    result=store.migrate_experiment_runs()
    assert result['moved']==0 and result['repaired']==1
    assert store.get(run_id)['batch_id']==batch
    assert evidence(store.path(run_id))==before
    assert not old.exists()


def test_new_experiment_owns_its_storage_before_engine_and_provider_are_created(tmp_path):
    store=Store(tmp_path)
    run=Run(EpisodeConfig(),store,ownership={'batch_id':'a'*32,'test_id':'test-one'})
    assert run.directory==tmp_path/'batches'/('a'*32)/'tests'/digest('test-one')[:24]/'runs'/run.id
    assert run.engine.log_path.parent==run.directory
    assert run.cognition.path.parent==run.directory
    assert (run.directory/'config.json').is_file()
    assert not (tmp_path/'runs'/run.id).exists()
    assert not store.list(scope='standalone')


def test_api_lists_are_separate_and_old_replay_and_export_links_still_work(tmp_path):
    async def check():
        app=create_app(tmp_path)
        store=app.state.store
        normal,experiment,batch='a'*32,'b'*32,'c'*32
        legacy_run(store,normal)
        legacy_run(store,experiment)
        queue(store,batch,experiment)
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
                assert [r['id'] for r in (await client.get('/api/runs')).json()]==[normal]
                assert [r['id'] for r in (await client.get('/api/runs?scope=experiment')).json()]==[experiment]
                assert len((await client.get('/api/runs?scope=all')).json())==2
                own=await client.get(f'/api/batches/{batch}/runs?test_id=test-one')
                assert [r['id'] for r in own.json()]==[experiment]
                assert (await client.get(f'/api/batches/{batch}/runs?test_id=another-test')).json()==[]
                assert (await client.get(f'/api/runs/{experiment}/frame')).json()['tick']==0
                assert (await client.get(f'/api/runs/{experiment}/config')).status_code==200
                archive=await client.get(f'/api/runs/{experiment}/export')
                assert archive.status_code==200 and archive.content.startswith(b'PK')
                assert (await client.delete(f'/api/runs/{experiment}')).status_code==409
                assert (await client.get('/api/runs?scope=invalid')).status_code==422
    asyncio.run(check())


def test_paths_cannot_escape_storage(tmp_path):
    store=Store(tmp_path)
    with pytest.raises(ValueError,match='Invalid experiment ID'):
        store.location({'id':'a'*32,'batch_id':'../../outside'})
    with pytest.raises(ValueError,match='outside'):
        store.contained_path(tmp_path.parent/'outside')
