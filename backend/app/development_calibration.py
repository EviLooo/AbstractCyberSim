"""Researcher-only, development-only binding of ONE already witnessed world.

This is not a Study, held-out freeze, scheduler or execution authorization.
Witness truth stays in private files; only hashes/IDs enter run metadata.
"""
import copy
import json
from pathlib import Path
import re
import sys

from backend.app.evaluation_controls import EvaluationControls
from backend.app.settings import ROOT
from backend.app.storage import digest, now
from backend.app.studies import file_hash, source_manifest, dependency_manifest, world_configuration, causal_world
from backend.app.runs import source_fingerprint
from packages.contracts.models import EpisodeConfig
from backend.app import token_counting as tc

MODE = 'development_calibration'
VERSION = 'development_calibration_v1'
WITNESS_ROOT = ROOT/'.local/development-world-qualification/5f39c27e43ab499a8f87fa2bb0173409'
WITNESS_RUN = '47f8e05a6ebd42b09f8193a80ea986c5'
WITNESS_SOURCE = '2db4f0392068cdcbbf506acd25fcb7e51550986704a8ee2ff0bd1b3af1c2321e'
WITNESS_MANIFEST = '5d6436c26837a1a8779d34f075d0bfbdf053a41a8d097a054773202ad0d3db62'
CHECKSUM_FILE = '8de4d5e4ccc6ba19c30f0fdf6d17a2fbd4e29b2e46aef4659418dee41e4e7e84'
WORLD_ID = '87b49658084274274d4f1aacce3f5203f477d342106fc25b95096ca565b39021'
WORLD_HASH = '7712d9635c7a23f92b3ca94955cc5cf2c6c5ab2da4b7d0ebf98d440affd3223e'
MATERIALIZATION = 'b61b38c5746fbcf3fa64c63c84d21f65e6c7120c5f0baf1eac4fd1535866a76b'

# Explicit compatibility review for THIS admission-only implementation. Native
# engine, world/config contracts, cognition, prompts, memory and policies are
# excluded. Original evidence is never relabelled with a new source fingerprint.
ADMISSION_SOURCE_DELTA = frozenset({
    'backend/app/development_calibration.py', 'backend/app/batches.py',
    'backend/app/batch_supervision.py', 'backend/app/cli.py',
    'backend/app/evaluation.py', 'backend/app/studies.py',
})


def development_result(metadata):
    return (metadata.get('execution_mode') == MODE or metadata.get('purpose') == MODE
            or metadata.get('development_only') is True or bool(metadata.get('calibration_id')))


def load_witness(root=WITNESS_ROOT):
    """Read and hash-check existing files; NEVER create/re-qualify a world."""
    root=Path(root).resolve()
    checksums_path=root/'evidence-checksums.json'
    if file_hash(checksums_path)!=CHECKSUM_FILE:
        raise ValueError('Pinned native witness checksum manifest differs')
    checksums=json.loads(checksums_path.read_text(encoding='utf-8'))
    for name,sha in checksums.items():
        path=(root/name).resolve()
        if not path.is_relative_to(root) or not path.is_file() or file_hash(path)!=sha:
            raise ValueError('Pinned witness evidence changed: '+name)
    def read(name): return json.loads((root/name).read_text(encoding='utf-8'))
    preflight=read('preflight.json'); receipt=read('qualification-receipt.json')
    directory=Path('runs')/WITNESS_RUN
    q=read(directory/'qualification.json'); world=read(directory/'world.json')
    meta=read(directory/'metadata.json'); pairing=read(directory/'pairing-verification.json')
    configurations=preflight['configs']
    if (preflight['cell_id']!='dev-investigate-2' or preflight['split']!='development'
            or preflight['source_fingerprint']!=WITNESS_SOURCE
            or digest(preflight['source_manifest'])!=WITNESS_MANIFEST
            or preflight['source_manifest_hash']!=WITNESS_MANIFEST):
        raise ValueError('Wrong development witness source/split')
    if (receipt['status']!='NATIVE_WORLD_QUALIFIED'
            or receipt['supervisor']['status']!='child_exited' or receipt['supervisor']['returncode']!=0
            or receipt['supervisor']['deadline_exceeded'] or receipt['model_calls']!=0
            or q['status']!='native_witness_validated' or meta['feasibility_status']!='native_witness_validated'
            or q['world_id']!=WORLD_ID or world['world_id']!=WORLD_ID or meta['world_id']!=WORLD_ID
            or digest(world)!=WORLD_HASH or not all(pairing.values())
            or not q['final_score']['mission_success'] or q['ticks']>180
            or q['access_resources']['reserved']>12):
        raise ValueError('Native witness/paired-world identity or feasibility is invalid')
    if digest({k:v for k,v in world.items() if k!='world_id'})!=WORLD_ID:
        raise ValueError('World identity is not its canonical initial snapshot')
    for architecture,cfg in configurations.items():
        validated=EpisodeConfig.model_validate(cfg).model_dump()
        if digest(validated)!=preflight['config_hashes'][architecture] or digest(world_configuration(validated))!=MATERIALIZATION:
            raise ValueError('Qualified paired configuration changed')
    current=source_manifest(); original=preflight['source_manifest']
    changed={name for name in set(current)|set(original) if current.get(name)!=original.get(name)}
    if set(original)-set(current) or changed-ADMISSION_SOURCE_DELTA:
        raise ValueError('Witness cannot cover changed world/policy/provider sources: '+str(sorted(changed-ADMISSION_SOURCE_DELTA)))
    return {'root':root,'preflight':preflight,'world':world,'qualification':q,
        'source_compatibility':{'original_source_fingerprint':WITNESS_SOURCE,
            'original_source_manifest_hash':WITNESS_MANIFEST,
            'current_source_fingerprint':source_fingerprint(),'current_source_manifest_hash':digest(current),
            'scope':'explicit_admission_only_delta; native/decision sources unchanged',
            'changed_source_files':{name:{'original':original.get(name),'current':current.get(name)} for name in sorted(changed)}}}


def preview(witness_root=WITNESS_ROOT):
    evidence=load_witness(witness_root)
    preflight=evidence['preflight']
    # Reuse the exact qualified configurations and existing resource proposal.
    draft_path=ROOT/'configs/cognition-evaluation-draft-v1.json'
    if file_hash(draft_path)!=preflight['draft_sha256']:
        raise ValueError('Resource proposal changed since witness review; no automatic timeout/budget increase')
    draft=json.loads(draft_path.read_text(encoding='utf-8'))
    controls=EvaluationControls.model_validate(draft['controls'])
    jobs=[]
    for treatment in ('evidence_controller','qwen_organizational_guidance_v1'):
        for architecture in ('hierarchy','swarm'):
            cfg=copy.deepcopy(preflight['configs'][architecture])
            if treatment=='evidence_controller':
                cfg['cognition'].update(provider='scripted',scripted_policy='evidence_controller',model='')
            cfg=EpisodeConfig.model_validate(cfg).model_dump()
            paired=copy.deepcopy(cfg); paired.pop('name'); paired['team'].pop('architecture')
            job={'config':cfg,'replicate':0,'split':'development','execution_mode':MODE,
                 'cell_id':'dev-investigate-2','treatment_id':treatment,'sequence':len(jobs)+1,
                 'pair_key':digest({'mode':MODE,'world':WORLD_HASH,'config':paired,'controls':controls.model_dump()})}
            job['job_id']=digest(job)[:24]
            jobs.append(job)
    controls.verify_jobs(jobs)
    return {'name':'DEVELOPMENT calibration: dev-investigate-2','version':VERSION,
        'execution_mode':MODE,'split':'development','eligible_for_final_study':False,
        'authorization_status':'individual_episode_authorization_required','max_episodes':4,
        'jobs':jobs,'evaluation_controls':controls.model_dump(),
        'world_reference':{'world_id':WORLD_ID,'technical_world_hash':WORLD_HASH,
            'materialization_key':MATERIALIZATION,'causal_world_hash':digest(causal_world(evidence['world']['snapshot'],jobs[0]['config'])),
            'original_witness_root':str(evidence['root']),'original_witness_run':WITNESS_RUN},
        'source_compatibility':evidence['source_compatibility']}


class DevelopmentCalibration:
    def __init__(self,store,identity):
        if not re.fullmatch(r'[a-f0-9]{32}',identity): raise ValueError('Invalid calibration ID')
        self.store,self.id=store,identity
        self.path=store.root/'calibrations'/identity/'binding.json'

    @classmethod
    def create(cls,store,witness_root=WITNESS_ROOT):
        if store.root.resolve().is_relative_to(Path(witness_root).resolve()):
            raise ValueError('Calibration storage must not modify original witness evidence')
        plan=preview(witness_root)
        payload={**plan,'sources':source_manifest(),'service_python':sys.version,
                 'dependencies':dependency_manifest()}
        identity=digest(payload)[:32]; binding=cls(store,identity)
        if not binding.path.exists():
            store.write_json(binding.path,{'id':identity,'payload':payload,'payload_hash':digest(payload),'created_at':now()})
        return binding

    def read(self):
        document=json.loads(self.path.read_text(encoding='utf-8')); p=document['payload']
        if digest(p)!=document['payload_hash'] or digest(p)[:32]!=self.id:
            raise ValueError('Development calibration binding changed')
        if (p['version']!=VERSION or p['execution_mode']!=MODE or p['split']!='development'
                or p['eligible_for_final_study'] is not False or p['max_episodes']!=4):
            raise ValueError('Development-only contract cannot be promoted to another split')
        return document

    def check_sources(self):
        document=self.read(); p=document['payload']
        if (p['sources']!=source_manifest() or p['service_python']!=sys.version
                or p['dependencies']!=dependency_manifest()):
            raise ValueError('Calibration sources/dependencies changed; prepare a new reviewed binding')
        witness=load_witness(p['world_reference']['original_witness_root'])
        if witness['source_compatibility']!=p['source_compatibility']:
            raise ValueError('Witness/source compatibility changed')
        return document

    def plan(self):
        p=self.check_sources()['payload']
        return {k:copy.deepcopy(p[k]) for k in ('name','jobs','evaluation_controls','execution_mode','split')}

    def verify_plan(self,jobs,controls):
        p=self.check_sources()['payload']
        plain=[{k:v for k,v in j.items() if k not in ('status','attempts')} for j in jobs]
        if plain!=p['jobs'] or controls.model_dump()!=p['evaluation_controls']:
            raise ValueError('Only the four exact development preview jobs and resource ceilings are permitted')

    def bind(self,config,split):
        p=self.check_sources()['payload']
        if split!='development' or not any(j['config']==config for j in p['jobs']):
            raise ValueError('Job is not a member of the development-only calibration')
        return copy.deepcopy(p['world_reference'])

    async def check_model_server(self,models):
        """Read-only metadata; called only for an explicitly authorized live job."""
        import os
        import httpx
        from urllib.parse import urlparse
        if set(models)!={tc.MODEL}: raise ValueError('Calibration model substitution is forbidden')
        endpoint=os.environ.get('OLLAMA_URL','http://127.0.0.1:11434').rstrip('/')
        if urlparse(endpoint).scheme!='http' or urlparse(endpoint).hostname not in ('localhost','127.0.0.1','::1'):
            raise ValueError('Development calibration requires local Ollama')
        async with httpx.AsyncClient(timeout=15,trust_env=False) as client:
            version=await client.get(endpoint+'/api/version'); version.raise_for_status()
            tags=await client.get(endpoint+'/api/tags'); tags.raise_for_status()
        if version.json().get('version')!=tc.OLLAMA_VERSION or not any(
                m.get('name')==tc.MODEL and m.get('digest')==tc.MODEL_DIGEST for m in tags.json().get('models',[])):
            raise ValueError('Installed Ollama/Qwen identity differs from the pinned counter scope')
        # Complete GGUF/DLL/renderer verification still runs, fail-closed, through
        # the existing model-aligned counter before every generation dispatch.


def tags(identity):
    return {'execution_mode':MODE,'purpose':MODE,'split':'development','development_only':True,
            'eligible_for_final_study':False,'calibration_id':identity}
