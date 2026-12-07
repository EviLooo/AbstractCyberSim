import copy
from types import SimpleNamespace

import pytest
from packages.contracts.models import EpisodeConfig
from packages.contracts.delegation import DelegatedObjective
from backend.app.pr4_adapter import PR4Hierarchy
from backend.app.providers import InvalidDecision
from tests.research.helpers import config


def report():
    return {'id':'report1','sender':'Red_0','recipient':'Coordinator','kind':'report',
        'status':'delivered','created_tick':1,'due_tick':2,'resolved_tick':2,
        'evidence_ids':['Red_0:1:1'],'payload':{'known':{'hostname':['entry','server'],'ip_address':['10.0.0.2'],'subnet':['10.0.0.0/24']},
        'sessions':[{'id':0,'hostname':'entry','active':True,'controller':True,'privileged':False}],
        'candidates':[],'research_evidence':[]}}


def setup():
    cfg=config();cfg['team']['hierarchy_mode']='pr4_v2'
    controller=PR4Hierarchy(EpisodeConfig.model_validate(cfg),['Red_0'])
    view,review,_=controller.coordinator_view({'delivered_reports':[report()],
            'mission':{'target_names':['target']}},2)
    assert review
    return controller,view


def objective(tick=2,revision=1):
    return DelegatedObjective(objective_id='free_goal',revision=revision,worker='Red_0',
        goal='Assess alternative explanations for the observed service response.',
        allowed_scope={'targets':['10.0.0.0/24'],'source_hosts':['entry']},
        supporting_evidence_ids=['Red_0:1:1'],assigned_tick=tick,expires_tick=tick+20,
        completion_criteria='Report findings and uncertainty; ask the coordinator to review.').model_dump()


def command(controller,raw,tick):
    return controller.issue(raw,[report()],[],tick)['Red_0']


def deliver(memory,payload,tick):
    memory.inbox.append({'id':str(tick),'sender':'Coordinator','recipient':'Red_0','kind':'objective',
        'status':'delivered','created_tick':tick-1,'due_tick':tick,'resolved_tick':tick,
        'payload':payload,'evidence_ids':payload['evidence_ids']})


def memory():
    fields={'10.0.0.2':{'fields':{'System info':{'Hostname':'server'}},'evidence_ids':['Red_0:1:1']}}
    native={'known':{'hostname':['entry','server'],'ip_address':['10.0.0.2'],'subnet':['10.0.0.0/24']},
            'sessions':[{'id':0,'hostname':'entry','active':True,'controller':True,'privileged':False}],
            'scan_cache':{'0':{}},'catalog':{'version':'fixture'},'pending_action':None}
    m=SimpleNamespace(actor='Red_0',hosts=fields,reported_hosts={},research_evidence=[],
        accepted_peer_evidence=set(),view=native,history=[],inbox=[],evidence_ids=lambda:['Red_0:1:1'])
    m.public_view=lambda mission,budget:{'actor':m.actor,'native':copy.deepcopy(m.view),'history':[],
        'hosts':copy.deepcopy(m.hosts),'reported_hosts':{},'research_evidence':[], 'inbox':copy.deepcopy(m.inbox)}
    return m


def test_pr4_free_goals_subnet_scope_and_source_ownership():
    h,_=setup();m=memory();cmd=command(h,{'objectives':[objective()]},2)
    deliver(m,cmd,3);view=h.worker_context(m,3,{}, {})
    assert view['delegated_objective']['goal']==objective()['goal']
    assert view['objective_state']['status']=='active'
    allowed=next(p for p in view['eligible_candidates'] if p['action']=='DiscoverNetworkServices')
    assert h.permits_candidate(allowed,view)
    decision={'proposal':allowed,'pr4_progress':{'objective_id':'free_goal','revision':1,'status':'progress','summary':'Scanning','basis_evidence_ids':[]}}
    assert h.accept('Red_0',decision,view,memory=m) is None
    bad=copy.deepcopy(decision);bad['proposal']['session']=99
    assert h.accept('Red_0',bad,view,memory=m)
    bad=copy.deepcopy(decision);bad['pr4_progress']['revision']=0
    assert h.accept('Red_0',bad,view,memory=m)


def test_pr4_cancellation_revision_and_late_old_message_do_not_revive_goal():
    h,_=setup();m=memory();deliver(m,command(h,{'objectives':[objective()]},2),3)
    assert h.worker_context(m,3,{}, {})['delegated_objective']
    cancellation={'objective_id':'free_goal','worker':'Red_0','revision':2,'assigned_tick':3,'reason':'Reallocate investigation'}
    cmd=command(h,{'objectives':[],'cancellations':[cancellation]},3)
    assert h.worker_context(m,3,{}, {})['delegated_objective']
    deliver(m,cmd,4)
    assert h.worker_context(m,4,{}, {})['objective_state']['status']=='cancelled'
    replacement=command(h,{'objectives':[objective(4,3)]},4)
    deliver(m,replacement,5)
    assert h.worker_context(m,5,{}, {})['delegated_objective']['revision']==3
    m.inbox.append(m.inbox[0])
    assert h.worker_context(m,6,{}, {})['delegated_objective']['revision']==3


def test_pr4_completed_is_only_a_claim_and_protocol_block_requires_revision():
    h,_=setup();m=memory();deliver(m,command(h,{'objectives':[objective()]},2),3)
    view=h.worker_context(m,3,{}, {})
    value={'proposal':{'action':'Sleep'},'pr4_progress':{'objective_id':'free_goal','revision':1,
        'status':'completed','summary':'I think this is sufficient','basis_evidence_ids':[]}}
    assert h.accept('Red_0',value,view,memory=m) is None
    record={'proposal':{'action':'Sleep'},'valid':True,'outcome':'UNKNOWN'}
    h.after_observe(m,3,{}, {},record)
    assert h.report('Red_0')['status']=='completion_claimed'
    assert h.report_payload('Red_0')['objective_progress']['claim_is_verified_completion'] is False
    assert h.worker_context(m,4,{}, {})['objective_state']['status']=='completion_claimed'


def test_pr4_unknown_source_target_citation_and_reused_revision_are_rejected():
    h,_=setup()
    for field,value in [('source_hosts',['unowned']),('targets',['unknown'])]:
        bad=objective();bad['allowed_scope'][field]=value
        with pytest.raises(InvalidDecision,match='owned|known'):
            h.issue({'objectives':[bad]},[report()],[],2)
    command(h,{'objectives':[objective()]},2)
    with pytest.raises(InvalidDecision,match='revision'):
        h.issue({'objectives':[objective()]},[report()],[],2)


def test_all_implementations_are_plannable_paired_and_reported_separately():
    from backend.app.experiment_plans import ExperimentPlan,expand_plan
    from backend.app.benchmarks import summarize_batch
    from backend.app.hierarchy_registry import HIERARCHIES,create_hierarchy
    cfg=EpisodeConfig.model_validate(config(architecture='hierarchy'))
    teams=[]
    for mode in HIERARCHIES:
        team=cfg.team.model_copy(update={'hierarchy_mode':mode})
        settings=cfg.model_copy(update={'team':team})
        controller=create_hierarchy(settings,['Red_0','Red_1'])
        assert (controller is None)==(mode=='action_v1')
        teams.append({'id':mode,'name':'Centralized hierarchy','team':team.model_dump(),
            'cognition':cfg.cognition.model_dump(),'communication':cfg.communication.model_dump(),'schedule_mode':'per_worker'})
    plan=ExperimentPlan.model_validate({'name':'Compare hierarchy implementations','tests':[{
        'id':'test','name':'Investigate','environment':cfg.model_dump(),'organizations':teams,'repetitions':2,'random_seed':101}]})
    expanded=expand_plan(plan)
    assert len(expanded['jobs'])==6
    for trial in (0,1):
        jobs=[j for j in expanded['jobs'] if j['replicate']==trial]
        assert len({j['pair_key'] for j in jobs})==1
        assert len({j['config']['scenario']['world_seed'] for j in jobs})==1
        assert {j['config']['team']['hierarchy_mode'] for j in jobs}==set(HIERARCHIES)
    for job in expanded['jobs']:
        job.update(status='completed',attempts=[{'status':'completed','metrics':{'success':True,'charged_tokens':0}}])
    summary=summarize_batch(expanded)
    assert {g['hierarchy_mode'] for g in summary['groups']}==set(HIERARCHIES)
    assert all(g['completed']==2 for g in summary['groups'])


def test_historical_labels_are_recovered_without_changing_outcome_or_tokens(tmp_path):
    from backend.app.storage import Store
    store=Store(tmp_path)
    meta={'id':'a'*32,'architecture':'hierarchy','status':'completed','tick':31,
          'metrics':{'charged_tokens':12345,'success':True}}
    store.update(meta)
    store.write_json(store.path(meta['id'])/'config.json',{'team':{'hierarchy_mode':'objectives_v2'}})
    store.backfill_hierarchy_modes()
    saved=store.get(meta['id'])
    assert saved['hierarchy_mode']=='objectives_v2' and saved['metrics']==meta['metrics']
    assert saved['tick']==31 and saved['status']=='completed'
    store.backfill_hierarchy_modes()
    assert store.get(meta['id'])==saved
