"""Offline draft readiness only; no materialization, witness, freeze or repair."""
import ast
import copy
import json

from backend.app.evaluation_controls import EvaluationControls
from backend.app.storage import digest
from backend.app.studies import world_configuration, causal_world


def saved_witnesses(root):
    paths=list((root/'.local').glob('*/**/runs/*/world.json'))
    paths+=list((root/'artifacts/runs').glob('*/world.json'))
    records=[]
    for path in sorted(set(paths)):
        directory=path.parent
        needed=[directory/name for name in ('config.json','metadata.json','qualification.json')]
        if not all(p.is_file() for p in needed): continue
        config,meta,qualification=[json.loads(p.read_text(encoding='utf-8')) for p in needed]
        if config['scenario']['profile']!='enterprise_cc4_research': continue
        world=json.loads(path.read_text(encoding='utf-8'))
        records.append({'path':str(path),'config':config,'world':world,'metadata':meta,
                        'qualification':qualification})
    return records


def _linear_override_confirmed(root):
    source=(root/'packages/engine_worker/cc4/research/compiler.py').read_text(encoding='utf-8')
    for node in ast.walk(ast.parse(source)):
        if (isinstance(node,ast.If) and isinstance(node.test,ast.Compare)
                and len(node.test.comparators)==1 and isinstance(node.test.comparators[0],ast.Constant)
                and node.test.comparators[0].value=='linear_control' and len(node.body)==1):
            assignment=node.body[0]
            if (isinstance(assignment,ast.Assign) and len(assignment.targets)==1
                    and isinstance(assignment.targets[0],ast.Name) and assignment.targets[0].id=='variant'
                    and isinstance(assignment.value,ast.Constant) and assignment.value.value=='import_enabled'):
                return True
    return False


def audit_pairs(plan, witnesses, *, source_fingerprint, root):
    controls=EvaluationControls.model_validate(plan['evaluation_controls'])
    controls.verify_jobs(plan['jobs'])
    linear_rule=_linear_override_confirmed(root)
    cells={}
    for job in plan['jobs']:
        cells.setdefault(job['cell_id'],job)
    rows=[]; effective={}
    for cell,job in cells.items():
        cfg=job['config']; material=world_configuration(cfg)
        key=digest(material)
        matches=[r for r in witnesses if digest(world_configuration(r['config']))==key
            and r['qualification'].get('status')=='native_witness_validated'
            and r['metadata'].get('feasibility_status')=='native_witness_validated'
            and r['metadata'].get('config_hash')==digest(r['config'])
            and r['qualification'].get('world_id')==r['world'].get('world_id')==r['metadata'].get('world_id')]
        current=[r for r in matches if r['metadata'].get('code_fingerprint')==source_fingerprint]
        hashes={digest(r['world']) for r in current}
        row={'cell_id':cell,'split':job['split'],'materialization_key':key,
            'configuration_pair_matched':True,'historical_matching_witnesses':len(matches),
            'current_matching_witnesses':len(current),'technical_world_hash':next(iter(hashes)) if len(hashes)==1 else None,
            'causal_world_hash':digest(causal_world(current[0]['world']['snapshot'],cfg)) if len(hashes)==1 else None,
            'status':'WITNESSED_PAIR_CANDIDATE' if len(hashes)==1 else
                     'CONFLICTING_NATIVE_WORLDS' if len(hashes)>1 else 'MISSING_CURRENT_WITNESS',
            'blocking_reasons':[] if len(hashes)==1 else ['No unique current-source native witness'],
            'ready_for_heldout':False}
        normalized=copy.deepcopy(material)
        if cfg['scenario']['research']['recipe']=='linear_control' and linear_rule:
            normalized['scenario']['research']['condition_variant']='import_enabled'
        effective.setdefault(digest(normalized),[]).append(row)
        rows.append(row)
    # Source-confirmed forced linear variant: detect an actual ineffective split
    # knob, without importing CybORG or substituting invented native worlds.
    for group in effective.values():
        if len({r['split'] for r in group})>1:
            for row in group:
                row['status']='CAUSAL_SPLIT_COLLISION_CONFIRMED_FROM_SOURCE'
                row['blocking_reasons'].append('Forced linear variant makes these configurations identical in effect')
    by_causal={}
    for row in rows:
        if row['causal_world_hash']:
            by_causal.setdefault(row['causal_world_hash'],[]).append(row)
    for group in by_causal.values():
        if len({r['split'] for r in group})>1:
            for row in group:
                row['status']='SAVED_CAUSAL_SPLIT_COLLISION'
                row['blocking_reasons'].append('Same saved native causal world across splits')
    # A held-out witness alone does not prove all rule/role components were
    # qualified earlier. Study.create remains the full independent freeze gate.
    return {'version':'paired_world_audit_v1','source_fingerprint':source_fingerprint,
        'linear_override_confirmed':linear_rule,'cells':rows,
        'heldout_ready':False,'heldout_freeze_created':False,
        'limitations':['No native worlds or witnesses were generated.',
            'Configuration equality is not native-world proof.',
            'Existing Study causal-component/role coverage checks remain required.'],
        'audit_sha256':digest(rows)}
