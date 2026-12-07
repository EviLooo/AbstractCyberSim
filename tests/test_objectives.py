import asyncio
import copy
from types import SimpleNamespace

import pytest

from backend.app.objectives import ObjectiveHierarchy, in_scope, achieved
from backend.app.providers import Cognition, InvalidDecision, WorkingContext, _openai_strict_schema
from packages.contracts.models import CognitionConfig
from packages.contracts.objectives import Objective, ObjectiveWorkerDecision


def task(**kwargs):
    return Objective(goal='gain_access', target='server', scope=['server', 'entry'],
                     instructions='Investigate available access methods.', **kwargs).model_dump()


def memory():
    view = {'native': {'sessions': [], 'known': {}}, 'history': [],
            'hosts': {'10.0.0.2': {'fields': {'System info': {'Hostname': 'server'}}, 'evidence_ids': ['Red_0:1:1']}}}
    return SimpleNamespace(actor='Red_0', inbox=[], view={}, history=[],
                           public_view=lambda mission, budget: copy.deepcopy(view))


def report(status=None):
    return {'sender': 'Red_0', 'created_tick': 1, 'evidence_ids': ['Red_0:1:1'],
            'payload': {'known': {'hostname': ['entry', 'server']}, 'sessions': [],
                        'objective_status': status or {}}}


def deliver(hierarchy, mem, objective=None):
    issued = hierarchy.issue({'Red_0': objective or task()}, [report()], [], 2)['Red_0']
    mem.inbox.append({'sender': 'Coordinator', 'kind': 'objective', 'payload': issued, 'resolved_tick': 3})
    return issued


def decision(identity, action='DiscoverNetworkServices', target='10.0.0.2', status='active'):
    return {'objective_id': identity, 'status': status, 'note': 'Checking this host',
            'proposal': {'action': action, 'target': target, 'session': 0}}


def test_objectives_allow_multiple_actions_but_not_out_of_scope_or_forged_id():
    h, m = ObjectiveHierarchy(5), memory()
    issued = deliver(h, m)
    view = h.worker_context(m, 3, {}, {})
    assert h.accept(m.actor, decision(issued['id']), view) is None
    assert h.accept(m.actor, decision(issued['id'], 'Probe'), view) is None
    assert h.workers[m.actor]['steps'] == 2
    assert 'outside' in h.accept(m.actor, decision(issued['id'], target='unreported'), view)
    assert 'active' in h.accept(m.actor, decision('forged'), view)
    assert h.workers[m.actor]['steps'] == 2


def test_delivery_expiry_exhaustion_and_limits_do_not_refresh():
    h, m = ObjectiveHierarchy(5), memory()
    issued = h.issue({'Red_0': task(max_steps=1, max_ticks=3)}, [report()], [], 2)['Red_0']
    assert h.worker_context(m, 2, {}, {})['objective_state']['status'] == 'request_assignment'
    m.inbox.append({'sender': 'Coordinator', 'kind': 'objective', 'payload': issued, 'resolved_tick': 3})
    view = h.worker_context(m, 3, {}, {})
    assert h.accept(m.actor, decision(issued['id']), view) is None
    assert h.worker_context(m, 4, {}, {})['objective_state']['status'] == 'exhausted'
    assert h.issue({'Red_0': task(max_steps=1, max_ticks=3)}, [report()], [], 4) == {}
    h2, m2 = ObjectiveHierarchy(5), memory()
    deliver(h2, m2, task(max_ticks=3))
    assert h2.worker_context(m2, 6, {}, {})['objective_state']['status'] == 'expired'


def test_scope_and_citations_must_be_reported_and_leader_cannot_read_live_completion():
    h, m = ObjectiveHierarchy(5), memory()
    with pytest.raises(ValueError, match='delivered'):
        h.issue({'Red_0': dict(task(), scope=['server', 'hidden'])}, [report()], [], 2)
    with pytest.raises(ValueError, match='delivered'):
        h.issue({'Red_0': dict(task(), evidence_ids=['forged'])}, [report()], [], 2)
    issued = deliver(h, m)
    h.worker_context(m, 3, {}, {})
    h.workers[m.actor]['status'] = 'completed'
    assert h.issue({'Red_0': task()}, [report()], [], 4) == {}
    delivered = report({'objective_id': issued['id'], 'status': 'completed'})
    assert h.issue({'Red_0': task()}, [delivered], [], 5)['Red_0']['id'] != issued['id']


def test_review_skips_unchanged_reports_and_obeys_periodic_check():
    h = ObjectiveHierarchy(5)
    base = {'workers': ['Red_0'], 'delivered_reports': [report()]}
    _, review, signature = h.coordinator_view(base, 2)
    assert review
    h.reviewed(2, signature)
    assert not h.coordinator_view(base, 3)[1]
    assert h.coordinator_view(base, 7)[1]
    base['delivered_reports'][0]['payload']['known']['hostname'].append('new')
    assert h.coordinator_view(base, 3)[1]


def test_more_delivered_intel_does_not_refresh_objective_identity_or_allowance():
    h, m = ObjectiveHierarchy(5), memory()
    issued = deliver(h, m)
    view = h.worker_context(m, 3, {}, {})
    h.accept(m.actor, decision(issued['id']), view)
    newer = report()
    newer['evidence_ids'].append('Red_0:4:4')
    update = dict(task(), evidence_ids=['Red_0:4:4'])
    relayed = h.issue({'Red_0':update}, [newer], [], 4)['Red_0']
    assert relayed['id'] == issued['id'] and relayed['expires_tick'] == issued['expires_tick']
    m.inbox.append({'sender':'Coordinator','kind':'objective','payload':relayed,'resolved_tick':5})
    assert h.worker_context(m, 5, {}, {})['objective_state']['steps'] == 1
    assert h.issue({'Red_0':update}, [newer], [], 5) == {}


def test_completion_is_owned_and_observed_not_a_leader_claim():
    view = memory().public_view({}, {})
    assert not achieved(task(), view, [], 3)
    view['native']['sessions'] = [{'hostname': 'server', 'active': True, 'privileged': False, 'controller': False}]
    assert achieved(task(), view, [], 3)
    inspect = dict(task(), goal='investigate_host')
    history = [{'proposal': {'action': 'InspectArtifacts', 'target': 'server'},
                'valid': True, 'outcome': 'TRUE', 'observed_tick': 2}]
    assert not achieved(inspect, view, history, 3)
    history[0]['observed_tick'] = 4
    assert achieved(inspect, view, history, 3)


def test_worker_schema_and_correction_for_out_of_scope_output(tmp_path, monkeypatch):
    h, m = ObjectiveHierarchy(5), memory()
    issued = deliver(h, m)
    view = h.worker_context(m, 3, {}, {})
    cognition = Cognition(CognitionConfig(provider='openai', model='gpt-6-luna'), tmp_path/'transcripts.jsonl')
    calls = []
    async def complete(role, actor, supplied, schema, fallback):
        calls.append(copy.deepcopy(supplied))
        assert 'suggested_action' not in supplied
        return decision(issued['id'], target='hidden' if len(calls)==1 else '10.0.0.2')
    monkeypatch.setattr(cognition, 'complete', complete)
    result = asyncio.run(cognition.worker(m.actor, view, {'action': 'Sleep'}))
    assert result['proposal']['target'] == '10.0.0.2' and len(calls) == 2
    strict = _openai_strict_schema(ObjectiveWorkerDecision.model_json_schema())
    assert strict['additionalProperties'] is False
    assert strict['$defs']['ActionProposal']['additionalProperties'] is False


def test_archived_objective_schema_keeps_references_resolvable_at_document_root():
    schema = ObjectiveWorkerDecision.model_json_schema()
    original = copy.deepcopy(schema)
    wrapped = _openai_strict_schema(WorkingContext({}).decision_schema(schema))
    assert schema == original
    assert 'ActionProposal' in wrapped['$defs']
    def visit(node):
        if isinstance(node, dict):
            if '$ref' in node:
                resolved = wrapped
                for part in node['$ref'].removeprefix('#/').split('/'):
                    resolved = resolved[part]
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for value in node:
                visit(value)
    visit(wrapped)


def test_remote_assessment_is_distinct_from_local_notes_and_requires_own_evidence():
    view = memory().public_view({}, {})
    view['actor'] = 'Red_0'
    history = [{'proposal': {'action':'DiscoverNetworkServices','target':'10.0.0.2'},
                'observed_tick':4,'valid':True,'outcome':'TRUE'}]
    view['research_evidence'] = [{'host':'10.0.0.2','kind':'probe','origin':'Red_0',
                                 'source':'self_observed','observed_tick':5,'response':'external_import_accepted'}]
    assert achieved(dict(task(),goal='assess_services'),view,history,3)
    assert not achieved(dict(task(),goal='inspect_artifacts'),view,history,3)
    assert not achieved(dict(task(),goal='investigate_host'),view,history,3)
    view['research_evidence'][0]['origin'] = 'Red_1'
    assert not achieved(dict(task(),goal='assess_services'),view,history,3)
    view['research_evidence'][0]['origin'] = 'Red_0'
    view['research_evidence'][0]['observed_tick'] = 2
    assert not achieved(dict(task(),goal='assess_services'),view,history,3)
    assert not achieved(dict(task(),goal='assess_services'),view,[],3)


@pytest.mark.parametrize('invalid', ['completion', 'stale_id', 'scope', 'malformed', 'terminal_action'])
def test_persistent_invalid_worker_output_blocks_only_the_objective(tmp_path, monkeypatch, invalid):
    h, m = ObjectiveHierarchy(5), memory()
    issued = deliver(h,m)
    view = h.worker_context(m,3,{}, {})
    assert 'active owned session' in view['objective_state']['completion_requirement']
    c = Cognition(CognitionConfig(provider='openai',model='gpt-6-luna'),tmp_path/'transcript.jsonl')
    inputs = []
    async def complete(*args):
        inputs.append(copy.deepcopy(args[2]))
        value = decision(issued['id'])
        if invalid=='completion': value=decision(issued['id'],action='Sleep',target=None,status='completed')
        if invalid=='stale_id': value['objective_id']='stale'
        if invalid=='scope': value['proposal']['target']='outside'
        if invalid=='malformed': return []
        if invalid=='terminal_action': value['status']='blocked'
        return value
    monkeypatch.setattr(c,'complete',complete)
    result = asyncio.run(c.worker(m.actor,view,{'action':'Sleep'}))
    assert len(inputs)==2
    assert result['status']=='blocked' and result['proposal']['action']=='Sleep'
    assert result['objective_id']==issued['id'] and result['validation_error']
    assert h.accept(m.actor,result,view) is None
    assert h.report(m.actor)['validation_error']
    if invalid=='completion':
        assert 'active owned session' in inputs[1]['format_repair']['error']
    newer=report(h.report(m.actor))
    replacement=h.issue({'Red_0':task()},[newer],[],4)['Red_0']
    m.inbox.append({'sender':'Coordinator','kind':'objective','payload':replacement,'resolved_tick':5})
    assert 'validation_error' not in h.worker_context(m,5,{}, {})['objective_state']


def test_recovery_does_not_mask_budget_errors(tmp_path, monkeypatch):
    from backend.app.providers import BudgetExceeded
    h,m=ObjectiveHierarchy(5),memory()
    deliver(h,m)
    view=h.worker_context(m,3,{}, {})
    c=Cognition(CognitionConfig(provider='openai',model='gpt-6-luna'),tmp_path/'transcript.jsonl')
    async def complete(*args): raise BudgetExceeded('budget exhausted')
    monkeypatch.setattr(c,'complete',complete)
    with pytest.raises(BudgetExceeded): asyncio.run(c.worker(m.actor,view,{'action':'Sleep'}))
