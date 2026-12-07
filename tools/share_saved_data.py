"""Export/import research evidence without keys, trash or a private SQLite database."""
import argparse
import hashlib
import io
import json
import re
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.app.storage import Store

KEY_PATTERN = re.compile(rb"sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}")

def build(source, output):
    store = Store(source)
    runs = store.list()
    if any(r['status']=='running' for r in runs):
        raise ValueError('Stop active runs before exporting a consistent snapshot')
    entries = {}
    checkpoints = 0
    for meta in runs:
        directory = store.path(meta['id'])
        if 'checkpoint_tick' in meta and (directory/'checkpoints'/f"{meta['checkpoint_tick']:06d}"/'manifest.json').exists():
            from backend.app.checkpoints import read_checkpoint
            read_checkpoint(store,directory,meta['checkpoint_tick'])
        for p in directory.rglob('*'):
            if not p.is_file() or p.suffix not in ('.json','.jsonl','.bin'):
                continue
            rel = p.relative_to(directory)
            if rel.parts[0]=='checkpoints':
                if len(rel.parts)!=3 or rel.parts[1]!=f"{meta.get('checkpoint_tick',-1):06d}" or rel.name not in ('manifest.json','engine.bin','service.bin'):
                    continue
                checkpoints += int(rel.name=='manifest.json')
            entries[p.relative_to(source).as_posix()] = p
    for p in (source/'batches').glob('*/queue.json'):
        if json.loads(p.read_text(encoding='utf-8')).get('status')!='deleted':
            entries[p.relative_to(source).as_posix()] = p
    aliases = source/'run-aliases.json'
    if aliases.exists(): entries['run-aliases.json']=aliases
    secrets=[]
    env=source.parent/'.env'
    if env.exists():
        for line in env.read_text(encoding='utf-8').splitlines():
            if line.strip().startswith('OPENAI_API_KEY='):
                value=line.split('=',1)[1].strip().strip('\"\'')
                if len(value)>15: secrets.append(value.encode())
    manifest={'format':'abstractcybersim-evidence-v1','runs':len(runs),'latest_checkpoints':checkpoints,'files':{}}
    output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=1,allowZip64=True) as archive:
        for i,(name,p) in enumerate(sorted(entries.items())):
            before=p.stat();digest=hashlib.sha256();carry=b'';written=0
            if p.name=='provider-transcripts.jsonl':
                def public(value):
                    if isinstance(value,dict):return {k:public(v) for k,v in value.items() if k!='encrypted_content'}
                    if isinstance(value,list):return [public(v) for v in value]
                    return value
                cleaned=''.join(json.dumps(public(json.loads(line)),ensure_ascii=False)+'\n' for line in p.read_text(encoding='utf-8').splitlines() if line.strip())
                incoming=io.BytesIO(cleaned.encode('utf-8'))
            else:incoming=p.open('rb')
            with incoming as src, archive.open(name,'w',force_zip64=True) as target:
                while chunk:=src.read(1024*1024):
                    scanned=carry+chunk
                    if KEY_PATTERN.search(scanned) or any(key in scanned for key in secrets):
                        raise ValueError('Credential-like data found in '+name)
                    carry=scanned[-512:];digest.update(chunk);target.write(chunk);written+=len(chunk)
            if p.stat().st_mtime_ns!=before.st_mtime_ns or p.stat().st_size!=before.st_size:
                raise ValueError('Source changed during export: '+name)
            manifest['files'][name]={'sha256':digest.hexdigest(),'bytes':written}
            if i%300==0: print(f'Packaged {i}/{len(entries)} files',flush=True)
        archive.writestr('SHARED_DATA_MANIFEST.json',json.dumps(manifest,indent=2))
    checksum=hashlib.sha256(output.read_bytes()).hexdigest()
    return dict(manifest,files=len(entries),archive_sha256=checksum,archive_bytes=output.stat().st_size)

def install(archive_path, destination, expected_sha256, checkpoints=False):
    if destination.exists() and any(destination.iterdir()):
        raise ValueError('Destination must be empty; your existing data is never overwritten')
    digest=hashlib.sha256()
    with archive_path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):digest.update(chunk)
    if digest.hexdigest()!=expected_sha256:
        raise ValueError('Archive SHA-256 does not match the published manifest')
    with zipfile.ZipFile(archive_path) as archive:
        manifest=json.loads(archive.read('SHARED_DATA_MANIFEST.json'))
        if manifest.get('format')!='abstractcybersim-evidence-v1':raise ValueError('Unsupported dataset')
        names=archive.namelist()
        if len(set(names))!=len(names) or set(names)!=(set(manifest['files'])|{'SHARED_DATA_MANIFEST.json'}):
            raise ValueError('Unexpected or duplicate archive members')
        destination.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=destination.parent,prefix='.shared-import-') as temporary:
            stage=Path(temporary)
            for name,info in manifest['files'].items():
                p=stage/name
                if '\\' in name or not p.resolve().is_relative_to(stage.resolve()) or Path(name).is_absolute() or ':' in name:
                    raise ValueError('Unsafe archive member')
                if not checkpoints and '/checkpoints/' in name:continue
                p.parent.mkdir(parents=True,exist_ok=True);digest=hashlib.sha256();size=0
                with archive.open(name) as source,p.open('wb') as output:
                    while chunk:=source.read(1024*1024):
                        digest.update(chunk);size+=len(chunk);output.write(chunk)
                if digest.hexdigest()!=info['sha256'] or size!=info['bytes']:raise ValueError('Evidence checksum mismatch')
            # Do not unpickle anything here. Explicit opt-in only re-signs trusted,
            # published checkpoint hashes with a newly generated local HMAC key.
            store=Store(stage)
            for p in sorted(stage.rglob('metadata.json')):
                meta=json.loads(p.read_text(encoding='utf-8'))
                if not checkpoints:meta.pop('checkpoint_tick',None)
                if meta['status']=='running':meta.update(status='interrupted',termination_reason='shared_snapshot')
                store.update(meta)
            if checkpoints:
                from backend.app.checkpoints import signature
                for p in stage.rglob('checkpoints/*/manifest.json'):
                    checkpoint=json.loads(p.read_text(encoding='utf-8'));checkpoint.pop('signature',None)
                    for member,expected in checkpoint['files'].items():
                        if member not in ('engine.bin','service.bin') or hashlib.sha256((p.parent/member).read_bytes()).hexdigest()!=expected:
                            raise ValueError('Invalid checkpoint file')
                    checkpoint['signature']=signature(store,checkpoint);store.write_json(p,checkpoint)
            # Close short-lived SQLite handles before copying on Windows.
            import gc;gc.collect()
            if destination.exists():
                if any(destination.iterdir()):raise ValueError('Destination changed during import; refusing overwrite')
                destination.rmdir()
            stage.rename(destination)
    return {'runs':manifest['runs'],'destination':str(destination),'checkpoint_import':checkpoints}

def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='command',required=True)
    export=sub.add_parser('build');export.add_argument('--source',type=Path,required=True);export.add_argument('--output',type=Path,required=True)
    load=sub.add_parser('import');load.add_argument('archive',type=Path);load.add_argument('--destination',type=Path,required=True);load.add_argument('--sha256',required=True);load.add_argument('--with-checkpoints',action='store_true',help='Trust the published native pickle snapshots; engine/code compatibility is still required')
    get=sub.add_parser('download');get.add_argument('--destination',type=Path,default=ROOT/'artifacts'/'shared-research');get.add_argument('--with-checkpoints',action='store_true')
    args=parser.parse_args()
    if args.command=='build':result=build(args.source.resolve(),args.output.resolve())
    elif args.command=='import':result=install(args.archive.resolve(),args.destination.resolve(),args.sha256,args.with_checkpoints)
    else:
        published=json.loads((ROOT/'examples'/'shared-research.json').read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory() as temporary:
            archive=Path(temporary)/'shared-research.zip';urllib.request.urlretrieve(published['url'],archive)
            result=install(archive,args.destination.resolve(),published['archive_sha256'],args.with_checkpoints)
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
