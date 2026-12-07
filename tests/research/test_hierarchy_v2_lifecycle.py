"""Lifecycle consistency and justified reviews. Synthetic data/mocked cognition
only; no native processes, HTTP generation or changes to mission success.
"""
import asyncio
import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from backend.app.hierarchy_v2 import GoalCognition, GoalOrganization
from backend.app.policies import candidates
from backend.app.providers import InvalidDecision
from backend.app.runs import Run
from backend.app.storage import Store
from packages.contracts.delegation import ObjectiveCancellation
from tests.research.test_hierarchy_v2 import (
    no_native_or_network, settings, memory, goal, setup_assignment, deliver,
)


def cancel(tick=4, revision=2, **changes):
    return dict(objective_id='investigate-local', worker='Red_0', revision=revision,
                assigned_tick=tick, reason='Delivered report identifies an unresolved blocker', **changes)


def report(org, actor='Red_0', created=3, received=4, **updates):
    message = copy.deepcopy(org.reports[actor])
    message.update(id=f'report-{actor}-{created}-{received}', created_tick=created,
                   due_tick=created+1, resolved_tick=received)
    message['payload'].update(updates)
    return message


def command(org, bus, value, tick, cancellation=False):
    field = 'cancellations' if cancellation else 'objectives'
    raw = {'objectives': [], field: [value]}
    tasks = org.validate_objectives(raw, tick)
    tasks, _ = org.admit_hierarchy_assignments(tasks, tick)
    for actor, payload in tasks.items():
        bus.enqueue('Coordinator', [actor], 'objective', payload, payload['evidence_ids'], tick)


def native_record(proposal, **updates):
    return dict(proposal=proposal, valid=True, outcome='TRUE', remaining_ticks=0,
                started_tick=3, completed_tick=3, observed_tick=3, **updates)


def test_cancellation_waits_for_delivery_and_cannot_revive_an_old_goal():
    m, org, bus, _ = setup_assignment(); deliver(m, bus)
    old = copy.deepcopy(m.inbox[-1]); p = candidates(m)[0]
    command(org, bus, cancel(), 4, cancellation=True)
    assert org.permits(m, p, 4)  # Issued is not delivered.
    deliver(m, bus, 5)
    assert not org.permits(m, p, 5)
    assert org.worker_states[m.actor]['state'] == 'cancelled'
    m.inbox = [old]  # A stale replay must not clear the cancellation watermark.
    assert org.delivered_objective(m, 6) is None
    assert org.worker_states[m.actor]['revision'] == 2
    command(org, bus, goal(tick=6, revision=3, objective_id='replacement'), 6)
    deliver(m, bus, 7)
    assert org.permits(m, p, 7)
    assert org.worker_states[m.actor]['state'] == 'active'


@pytest.mark.parametrize('fault', ['worker', 'identity', 'revision', 'clock', 'duplicate_worker'])
def test_cancellation_admission_rejects_bad_bindings(fault):
    _, org, _, _ = setup_assignment(); c = cancel()
    if fault == 'worker': c['worker'] = 'Red_1'
    if fault == 'identity': c['objective_id'] = 'unknown'
    if fault == 'revision': c['revision'] = 1
    if fault == 'clock': c['assigned_tick'] = 3
    raw = {'objectives': [], 'cancellations': [c]}
    if fault == 'duplicate_worker': raw['objectives'] = [goal(tick=4, revision=2)]
    with pytest.raises(InvalidDecision): org.validate_objectives(raw, 4)


def test_expiry_is_explicit_and_triggers_a_review_without_new_reports():
    m, org, bus, _ = setup_assignment(); deliver(m, bus)
    assert org.delivered_objective(m, 12)
    assert org.delivered_objective(m, 13) is None
    assert org.worker_states[m.actor]['state'] == 'expired'
    view = org.coordinator_view([], 13)
    assert 'objective_expired:Red_0' in view['review_reasons']
    org.last_review_tick = 13
    assert org.coordinator_view([], 14)['review_reasons'] == []


def test_identical_heartbeats_do_not_reset_the_periodic_review_clock():
    m, org, bus, _ = setup_assignment(); deliver(m, bus)
    state = org.progress_report(m, SimpleNamespace(objective_progress={}), 3,
                                native_record({'action':'Sleep'}))
    org.coordinator_view([report(org, objective_progress=state)], 4)
    org.last_review_tick = 4  # The delivery acknowledgement was reviewed.
    for tick in range(5, 9):
        view = org.coordinator_view([report(org, created=tick-1, received=tick, objective_progress=state)], tick)
        assert not view['review_reasons']
        org.admit_hierarchy_assignments({}, tick)  # No call was dispatched.
        assert org.last_review_tick == 4
    assert 'periodic_review' in org.coordinator_view([], 9)['review_reasons']


def test_older_and_retransmitted_reports_do_not_rollback_current_state():
    _, org, _, _ = setup_assignment()
    old = copy.deepcopy(org.reports['Red_0'])
    latest = report(org, created=4, received=5, known={'hostname': ['home_0', 'newly-observed'], 'ip_address': [], 'subnet': []})
    late = report(org, created=2, received=5)
    org.coordinator_view([latest, late], 5)
    assert org.reports['Red_0']['created_tick'] == 4
    replay = copy.deepcopy(latest); replay.update(id='retransmission', resolved_tick=6)
    assert org.coordinator_view([replay], 6)['review_reasons'] == []
    old.update(resolved_tick=6)
    org.coordinator_view([old], 6)
    assert org.reports['Red_0']['payload']['known']['hostname'] == ['home_0', 'newly-observed']
    assert old['id'] in org.ignored_report_ids
    conflict = copy.deepcopy(replay); conflict['payload']['known'] = {}
    with pytest.raises(InvalidDecision, match='Conflicting report'):
        org.coordinator_view([conflict], 6)


def test_aging_counter_only_is_not_new_information_but_staleness_is():
    _, org, _, _ = setup_assignment()
    record = dict(evidence_id='Red_0:0:0', observed_tick=0, received_tick=0, age=3, stale=False)
    assert org.coordinator_view([report(org, research_evidence=[record])], 4)['review_reasons']
    org.last_review_tick = 4
    unchanged = dict(record, age=4)
    assert not org.coordinator_view([report(org, created=4, received=5, research_evidence=[unchanged])], 5)['review_reasons']
    stale = dict(record, age=5, stale=True)
    assert org.coordinator_view([report(org, created=5, received=6, research_evidence=[stale])], 6)['review_reasons']
    assert org.reports['Red_0']['payload']['research_evidence'][0]['age'] == 5  # Payload was never compacted.


def test_native_failure_is_new_evidence_once_and_does_not_force_a_next_action():
    m, org, bus, _ = setup_assignment(); deliver(m, bus)
    probe = next(p for p in candidates(m) if p['action'] == 'Probe')
    failed = native_record(probe); failed['outcome'] = 'FALSE'
    cognition = SimpleNamespace(objective_progress={m.actor: dict(objective_id='investigate-local', revision=1,
        status='progress', summary='Checking this scope', decision_tick=3)})
    progress = org.progress_report(m, cognition, 3, failed)
    assert progress['state'] == 'blocked' and org.permits(m, probe, 4)
    inspect = next(p for p in candidates(m) if p['action'] == 'InspectArtifacts')
    assert org.permits(m, inspect, 4)  # Same goal, independent alternative action.
    view = org.coordinator_view([report(org, recent_actions=[failed], objective_progress=progress)], 4)
    assert 'native_result:Red_0' in view['review_reasons']
    org.last_review_tick = 4
    assert not org.coordinator_view([report(org, created=4, received=5,
        recent_actions=[failed], objective_progress=progress)], 5)['review_reasons']


def test_completion_claim_is_held_for_review_and_never_native_success(tmp_path):
    m, org, bus, _ = setup_assignment(); deliver(m, bus)
    c = GoalCognition(settings().cognition, tmp_path/'provider.jsonl')
    c.objective_progress[m.actor] = dict(objective_id='investigate-local', revision=1,
        status='completed', summary='Worker claims the objective is fulfilled', basis_evidence_ids=['Red_0:0:0'], decision_tick=3)
    action = native_record(candidates(m)[0]); action.update(outcome='IN_PROGRESS', remaining_ticks=1)
    p = org.progress_report(m, c, 3, action)
    assert p['state'] == 'completion_claimed' and p['claim_is_verified_completion'] is False
    assert p['last_native_record']['outcome'] == 'IN_PROGRESS'
    # No private worker state leaks before the report arrives at the leader.
    assert org.coordinator_view([], 3)['coordinator_goal_states'][m.actor]['state'] == 'issued'
    view = org.decision_view(m, m.public_view({}, {}), 4)
    assert view['delegated_objective'] is None
    assert asyncio.run(c.worker(m.actor, view, {'action':'Sleep'}))['action'] == 'Sleep'
    assert c.calls == 0 and c.objective_progress[m.actor]['decision_tick'] == 3
    received = org.coordinator_view([report(org, objective_progress=p)], 4)
    assert received['coordinator_goal_states'][m.actor]['state'] == 'completion_claimed'
    assert received['review_reasons']
    assert not org.permits(m, candidates(m)[0], 4)


def test_cancellation_does_not_fabricate_rollback_of_pending_native_work():
    m, org, bus, _ = setup_assignment(); deliver(m, bus)
    action = native_record(candidates(m)[0]); action.update(outcome='IN_PROGRESS', remaining_ticks=2)
    command(org, bus, cancel(), 4, cancellation=True); deliver(m, bus, 5)
    p = org.progress_report(m, SimpleNamespace(objective_progress={}), 5, action)
    assert p['state'] == 'cancelled'
    assert p['last_native_record']['remaining_ticks'] == 2
    assert p['claim_is_verified_completion'] is False


def test_unacknowledged_commands_trigger_review_after_delivery_was_possible():
    _, org, _, _ = setup_assignment()
    assert not org.coordinator_view([report(org, created=2, received=3)], 3)['review_reasons']
    assert 'objective_not_acknowledged:Red_0' in org.coordinator_view([report(org)], 4)['review_reasons']
    org.last_review_tick = 4
    assert not org.coordinator_view([report(org, created=4, received=5)], 5)['review_reasons']


def test_cancellation_schema_is_canonical():
    path = Path(__file__).resolve().parents[2]/'packages/contracts/schemas/ObjectiveCancellation.json'
    assert json.loads(path.read_text()) == ObjectiveCancellation.model_json_schema()
    with pytest.raises(ValidationError): ObjectiveCancellation.model_validate(dict(cancel(), proposal={'action':'Sleep'}))


def test_v2_checkpoint_restore_is_explicitly_blocked_before_native_start(tmp_path):
    run = Run(settings(), Store(tmp_path))
    assert run.meta['checkpoint_restore_policy'] == 'blocked_unqualified_v2'
    with pytest.raises(ValueError, match='unqualified and blocked'):
        asyncio.run(run.restore_checkpoint(run.meta, 0))


def test_stop_preserves_goal_state_and_restore_remains_blocked(tmp_path):
    run = Run(settings(), Store(tmp_path))
    _, org, _, _ = setup_assignment(); run.organization = org
    closed = []
    async def close(): closed.append(True)
    run.engine = SimpleNamespace(close=close); run.meta['status'] = 'ready'
    asyncio.run(run.stop())
    assert run.meta['status'] == 'stopped' and closed
    assert run.organization.issued_objectives == org.issued_objectives
    with pytest.raises(ValueError, match='unqualified and blocked'):
        asyncio.run(run.restore_checkpoint(run.meta, 0))


def test_legacy_restore_still_delegates_to_existing_checkpoint_code(tmp_path, monkeypatch):
    from backend.app.checkpoints import CheckpointRun
    cfg = settings(); cfg.team.hierarchy_mode = 'action_assignment_v1'
    run = Run(cfg, Store(tmp_path)); called = []
    async def existing(self, parent, tick): called.append((parent, tick)); return 'existing-restore'
    monkeypatch.setattr(CheckpointRun, 'restore_checkpoint', existing)
    assert asyncio.run(run.restore_checkpoint({'id':'legacy'}, 2)) == 'existing-restore'
    assert called == [({'id':'legacy'}, 2)]


def test_repeated_progress_preserves_transition_clock_and_real_blocker_reviews_immediately():
    m, org, bus, _ = setup_assignment(); deliver(m, bus)
    claim = dict(objective_id='investigate-local', revision=1, status='progress',
                 summary='Continuing within the same scope', decision_tick=3)
    cognition = SimpleNamespace(objective_progress={m.actor: claim})
    action = native_record({'action':'Sleep'})
    first = org.progress_report(m, cognition, 3, action)
    org.coordinator_view([report(org, objective_progress=first)], 4); org.last_review_tick = 4
    claim['decision_tick'] = 4
    repeated = org.progress_report(m, cognition, 4, action)
    assert org.worker_states[m.actor]['changed_tick'] == 3
    assert not org.coordinator_view([report(org, created=4, received=5, objective_progress=repeated)], 5)['review_reasons']
    claim.update(status='blocked', summary='A new prerequisite is unavailable', decision_tick=5)
    blocked = org.progress_report(m, cognition, 5, action)
    assert org.worker_states[m.actor]['changed_tick'] == 5
    view = org.coordinator_view([report(org, created=5, received=6, objective_progress=blocked)], 6)
    assert 'objective_report:Red_0' in view['review_reasons']


def test_goal_waits_for_native_accepted_peer_evidence_without_resetting_block_clock():
    m, org, bus, _ = setup_assignment(); deliver(m, bus)
    peer_goal = goal(tick=4, revision=2, supporting_evidence_ids=['Red_1:0:0'])
    command(org, bus, peer_goal, 4); deliver(m, bus, 5)
    assert org.delivered_objective(m, 5) is None
    assert org.worker_states[m.actor]['state'] == 'blocked'
    assert org.worker_states[m.actor]['changed_tick'] == 5
    assert org.delivered_objective(m, 6) is None
    assert org.worker_states[m.actor]['changed_tick'] == 5
    # Simulated native registry acceptance, not an ID merely present in inbox.
    m.accepted_peer_evidence.add('Red_1:0:0')
    assert org.delivered_objective(m, 6).revision == 2
    assert org.worker_states[m.actor]['state'] == 'active'
    assert org.worker_states[m.actor]['changed_tick'] == 6
    assert m.inbox[-1]['resolved_tick'] == 5
