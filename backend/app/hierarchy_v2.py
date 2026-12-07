"""Opt-in goal delegation through existing cognition, transport and native gates.

No engine truth, provider implementation, private-memory transfer or context
encoding lives here. Reports of completion are claims, not native mission proof.
"""
import copy
import hashlib
import ipaddress
import json
from pydantic import ValidationError
from packages.contracts.models import ActionProposal
from packages.contracts.delegation import (
    VERSION, LIFECYCLE_VERSION, DelegatedObjective, ObjectiveBatch, ObjectiveWorkerDecision, ObjectiveCancellation,
)
from backend.app.policies import Organization, candidates, key
from backend.app.providers import Cognition, InvalidDecision, system_instructions


def enabled(config):
    return getattr(config.team, "hierarchy_mode", "action_assignment_v1") == "objective_delegation_v2"


def known_targets(view):
    known = view.get("known", {})
    return {v for field in ("hostname", "ip_address", "subnet") for v in known.get(field, [])}


def visible_ids(memory):
    # Same native/evidence boundary as the runtime, never another PrivateMemory.
    return (set(memory.evidence_ids()) | {r["evidence_id"] for r in memory.research_evidence}
            | set(memory.accepted_peer_evidence))


def target_in_scope(target, scope, memory):
    aliases = {target}
    for identifier, host in {**memory.reported_hosts, **memory.hosts}.items():
        fields = host.get("fields", {})
        names = {identifier, fields.get("System info", {}).get("Hostname")}
        names.update(str(i["IP Address"]) for i in fields.get("Interface", []) if "IP Address" in i)
        if target in names:
            aliases.update(n for n in names if n)
    for bound in scope.targets:
        if bound in aliases:
            return True
        try:
            network = ipaddress.ip_network(bound, strict=False)
        except ValueError:
            continue
        for alias in aliases:
            try:
                if ipaddress.ip_address(alias) in network:
                    return True
            except ValueError:
                pass
    return False


class GoalOrganization(Organization):
    assignment_kind = "objective"
    REVIEW_INTERVAL = 5

    def __init__(self, config, actors):
        super().__init__(config, actors)
        self.issued_objectives = {}
        self.objective_owners = {}
        self.issued_cancellations = {}
        self.worker_states = {}
        self.coordinator_states = {}
        self.report_signatures = {}
        self.progress_signatures = {}
        self.seen_results = set()
        self.last_review_tick = None
        self.review_reasons = []
        self.ignored_report_ids = []
        self.notified_expiries = set()
        self.unacknowledged_commands = set()

    def _report_events(self, message):
        """Semantic review triggers; transport/observation records stay intact."""
        actor, payload = message['sender'], message['payload']
        material = {k: payload.get(k) for k in ('known', 'sessions', 'possessed_tokens', 'research_evidence', 'belief_epoch')}
        material['candidates'] = sorted(key(p) for p in payload.get('candidates', []))
        if material['research_evidence'] is not None:
            material['research_evidence'] = [{k: v for k, v in e.items() if k != 'age'}
                                             for e in material['research_evidence']]
        progress = payload.get('objective_progress') or {}
        issued = self.issued_objectives.get(actor)
        cancellation = self.issued_cancellations.get(actor)
        if cancellation and (not issued or cancellation['revision'] > issued['revision']):
            issued = cancellation
        claim = progress.get('worker_claim')
        reasons = []
        if issued and (progress.get('objective_id'), progress.get('revision')) == (issued['objective_id'], issued['revision']):
            objective_state = {k: progress.get(k) for k in ('objective_id', 'revision', 'state')}
            if claim:
                # Re-sending the same claim with a later receipt/decision clock
                # alone is not new evidence. Original timestamps remain saved.
                objective_state['claim'] = {k: v for k, v in claim.items() if k != 'decision_tick'}
            progress_key = (actor, issued['revision'])
            progress_signature = json.dumps(objective_state, sort_keys=True)
            if self.progress_signatures.get(progress_key) != progress_signature:
                reasons.append('objective_report:' + actor)
                self.progress_signatures[progress_key] = progress_signature
            self.coordinator_states[actor] = {k: v for k, v in objective_state.items() if k != 'claim'}
        elif issued and message['created_tick'] >= issued['assigned_tick'] + 1 + self.config.communication.extra_delay:
            marker = (actor, issued['revision'])
            if marker not in self.unacknowledged_commands:
                self.unacknowledged_commands.add(marker)
                reasons.append('objective_not_acknowledged:' + actor)
        pending = payload.get('pending_action')
        material['pending'] = pending.get('proposal') if pending else None
        signature = json.dumps(material, sort_keys=True, separators=(',', ':'))
        if self.report_signatures.get(actor) != signature:
            reasons.append('new_report_information:' + actor)
            self.report_signatures[actor] = signature
        for record in payload.get('recent_actions', []):
            if record['proposal']['action'] == 'Sleep' or record.get('remaining_ticks', 0) or record.get('outcome') not in ('TRUE', 'FALSE'):
                continue
            identity = (actor, key(record['proposal']), record.get('started_tick'),
                        record.get('completed_tick'), record.get('observed_tick'), record.get('outcome'), record.get('valid'))
            if identity not in self.seen_results:
                self.seen_results.add(identity)
                reasons.append('native_result:' + actor)
        return reasons

    def coordinator_view(self, deliveries, tick):
        fresh, reasons = [], []
        newest = dict(self.reports)
        self.ignored_report_ids = []
        for message in deliveries:
            if (message.get('kind') != 'report' or message.get("sender") not in self.actors or message.get("recipient") != "Coordinator"
                    or message.get("status") != "delivered"
                    or not message.get("created_tick", tick) < message.get("due_tick", 0)
                    <= message.get("resolved_tick", tick + 1) <= tick):
                raise InvalidDecision("Coordinator requires authentic delivered report envelopes")
            old = newest.get(message['sender'])
            if old and message['created_tick'] <= old['created_tick']:
                if message['created_tick'] == old['created_tick'] and message['payload'] != old['payload']:
                    raise InvalidDecision('Conflicting report at the same actor/tick')
                self.ignored_report_ids.append(message['id'])
                continue
            fresh.append(message)
            newest[message['sender']] = message
            reasons.extend(self._report_events(message))
        view = super().coordinator_view(fresh, tick)
        for actor, objective in self.issued_objectives.items():
            marker = (actor, objective['revision'])
            cancelled = self.issued_cancellations.get(actor, {}).get('revision', 0) > objective['revision']
            if not cancelled and tick > objective['expires_tick'] and marker not in self.notified_expiries:
                reasons.append('objective_expired:' + actor)
                self.notified_expiries.add(marker)
                self.coordinator_states[actor] = dict(objective_id=objective['objective_id'], revision=objective['revision'], state='expired')
        if self.reports and self.last_review_tick is not None and tick - self.last_review_tick >= self.REVIEW_INTERVAL:
            reasons.append('periodic_review')
        self.review_reasons = list(dict.fromkeys(reasons))
        view.update(delegation_version=VERSION, issued_objectives=copy.deepcopy(self.issued_objectives),
                    objective_owners=copy.deepcopy(self.objective_owners),
                    issued_cancellations=copy.deepcopy(self.issued_cancellations),
                    coordinator_goal_states=copy.deepcopy(self.coordinator_states),
                    review_reasons=list(self.review_reasons))
        return view

    def scripted_assignments(self):
        # No disguised scripted objective planner in this first qualification.
        return {}

    def reported_progress(self, actor):
        return []  # Objective relays carry cited evidence, not extra session lists.

    @staticmethod
    def validate_snapshot(raw, tick, actors, reports_by_actor, issued_objectives, objective_owners=None, issued_cancellations=None):
        batch = ObjectiveBatch.model_validate(raw)
        tasks = {}
        reports = list(reports_by_actor.values())
        if any(r.get("sender") not in actors or r.get("recipient") != "Coordinator"
               or r.get("status") != "delivered" or r.get("resolved_tick", tick + 1) > tick for r in reports):
            raise InvalidDecision("Objective evidence must come from delivered worker reports")
        delivered = {e for r in reports for e in r.get("evidence_ids", [])
                     if isinstance(e, str) and e.split(":", 1)[0] == r["sender"]}
        known = set().union(*(known_targets(r["payload"]) for r in reports)) if reports else set()
        for objective in batch.objectives:
            actor = objective.worker
            if actor not in actors or actor in tasks or actor not in reports_by_actor:
                raise InvalidDecision("Objective needs a unique worker with a delivered report")
            old = issued_objectives.get(actor)
            if (objective_owners or {}).get(objective.objective_id, actor) != actor:
                raise InvalidDecision("Objective identity remains bound to its original worker")
            cancelled_revision = (issued_cancellations or {}).get(actor, {}).get('revision', 0)
            if objective.revision <= max(old['revision'] if old else 0, cancelled_revision):
                raise InvalidDecision("Objective revision must advance for this worker")
            if any(o["objective_id"] == objective.objective_id for a, o in issued_objectives.items() if a != actor):
                raise InvalidDecision("Objective identity belongs to another worker")
            own = reports_by_actor[actor]["payload"]
            sources = {s["hostname"] for s in own.get("sessions", []) if s["active"] and s["controller"]}
            if not set(objective.allowed_scope.source_hosts) <= sources:
                raise InvalidDecision("Objective cannot transfer an unowned reported controller")
            if not set(objective.allowed_scope.targets) <= known:
                raise InvalidDecision("Objective scope must be known in delivered reports")
            if not set(objective.supporting_evidence_ids) <= delivered:
                raise InvalidDecision("Objective cites missing or undelivered evidence")
            if objective.assigned_tick != tick:
                raise InvalidDecision("Objective assignment clock differs from this coordinator decision")
            tasks[actor] = {"objective": objective.model_dump(),
                            "evidence_ids": list(objective.supporting_evidence_ids)}
        for cancellation in batch.cancellations:
            actor = cancellation.worker
            old = issued_objectives.get(actor)
            if (actor not in actors or actor in tasks or not old or cancellation.objective_id != old['objective_id']
                    or cancellation.revision <= max(old['revision'], (issued_cancellations or {}).get(actor, {}).get('revision', 0))
                    or cancellation.assigned_tick != tick):
                raise InvalidDecision('Cancellation must identify this worker\'s current goal with a new revision and current clock')
            tasks[actor] = {'cancellation': cancellation.model_dump(), 'evidence_ids': []}
        return tasks

    def validate_objectives(self, raw, tick):
        return self.validate_snapshot(raw, tick, self.actors, self.reports, self.issued_objectives,
                                      self.objective_owners, self.issued_cancellations)

    def admit_hierarchy_assignments(self, tasks, tick):
        # Revalidate at the organization boundary even with mocked cognition.
        validated = self.validate_objectives({"objectives": [v["objective"] for v in tasks.values() if 'objective' in v],
            'cancellations': [v['cancellation'] for v in tasks.values() if 'cancellation' in v]}, tick)
        if set(validated) != set(tasks) or any(tasks[a] != validated[a] for a in tasks):
            raise InvalidDecision("Objective worker binding or relay evidence was altered")
        for actor, task in validated.items():
            if 'cancellation' in task:
                self.issued_cancellations[actor] = copy.deepcopy(task['cancellation'])
                self.coordinator_states[actor] = dict(objective_id=task['cancellation']['objective_id'],
                    revision=task['cancellation']['revision'], state='cancellation_issued')
                continue
            self.issued_objectives[actor] = copy.deepcopy(task["objective"])
            self.assignments[actor] = copy.deepcopy(task["objective"])
            self.objective_owners[task["objective"]["objective_id"]] = actor
            self.coordinator_states[actor] = dict(objective_id=task['objective']['objective_id'],
                revision=task['objective']['revision'], state='issued')
        if validated:
            self.last_review_tick = tick
        return validated, []

    def delivered_objective(self, memory, tick):
        messages = [m for m in memory.inbox if m.get("kind") == "objective"
                    and m.get("sender") == "Coordinator" and m.get("recipient") == memory.actor
                    and m.get("status") == "delivered" and m.get("resolved_tick", tick + 1) <= tick]
        if not messages:
            return None
        # A newer delivered revision supersedes the old one, even if expired or
        # invalid. Never silently revive an older assignment after replacement.
        def order(message):
            payload = message.get('payload', {})
            revision = payload.get('objective', payload.get('cancellation', {})).get('revision')
            return (revision if type(revision) is int else 1001, message["resolved_tick"])
        message = max(messages, key=order)
        previous = self.worker_states.get(memory.actor, {})
        if order(message)[0] < previous.get('revision', 0):
            return None
        if any(type(message.get(k)) is not int for k in ('created_tick', 'due_tick', 'resolved_tick')):
            return None
        if not message['created_tick'] < message['due_tick'] <= message['resolved_tick'] <= tick:
            return None
        if 'cancellation' in message['payload']:
            try:
                cancellation = ObjectiveCancellation.model_validate(message['payload']['cancellation'])
            except ValidationError:
                return None
            if cancellation.worker != memory.actor or cancellation.assigned_tick != message['created_tick']:
                return None
            self.worker_states[memory.actor] = dict(objective_id=cancellation.objective_id,
                revision=cancellation.revision, state='cancelled', changed_tick=message['resolved_tick'])
            return None
        try:
            objective = DelegatedObjective.model_validate(message["payload"]["objective"])
        except (ValidationError, KeyError):
            return None
        if any(type(message.get(k)) is not int for k in ("created_tick", "due_tick", "resolved_tick")):
            return None
        if (objective.worker != memory.actor or not objective.assigned_tick == message["created_tick"]
                or not message["created_tick"] < message["due_tick"] <= message["resolved_tick"] <= tick
                or tick > objective.expires_tick
                or not set(objective.supporting_evidence_ids) <= set(message["evidence_ids"])
                or not set(objective.supporting_evidence_ids) <= visible_ids(memory)):
            if tick > objective.expires_tick:
                self.worker_states[memory.actor] = dict(objective_id=objective.objective_id,
                    revision=objective.revision, state='expired', changed_tick=objective.expires_tick + 1)
            elif objective.worker == memory.actor and objective.assigned_tick == message['created_tick']:
                changed_tick = (previous.get('changed_tick', tick) if previous.get('revision') == objective.revision
                                and previous.get('reason') == 'objective_evidence_unavailable' else tick)
                self.worker_states[memory.actor] = dict(objective_id=objective.objective_id,
                    revision=objective.revision, state='blocked', changed_tick=changed_tick,
                    reason='objective_evidence_unavailable')
            return None
        if previous.get('revision') != objective.revision or previous.get('reason') == 'objective_evidence_unavailable':
            activated_tick = tick if previous.get('reason') == 'objective_evidence_unavailable' else message['resolved_tick']
            self.worker_states[memory.actor] = dict(objective_id=objective.objective_id,
                revision=objective.revision, state='active', changed_tick=activated_tick)
        elif previous.get('state') in ('completion_claimed', 'cancelled', 'expired'):
            return None
        return objective

    def permits(self, memory, proposal, tick):
        try:
            proposal = ActionProposal.model_validate(proposal).model_dump()
        except ValidationError:
            return False
        if proposal["action"] == "Sleep":
            return True
        objective = self.delivered_objective(memory, tick)
        if objective is None or not target_in_scope(proposal["target"], objective.allowed_scope, memory):
            return False
        own = {s["id"]: s for s in memory.view.get("sessions", []) if s["active"]}
        source = own.get(proposal["session"])
        local_inspection = bool(source and proposal["action"] == "InspectArtifacts" and proposal["target"] == source["hostname"])
        if (not source or not local_inspection and (not source["controller"] or source["hostname"] not in objective.allowed_scope.source_hosts)
                or proposal.get("source_host") not in (None, source["hostname"])
                or not set(proposal.get("basis_evidence_ids", [])) <= visible_ids(memory)):
            return False
        identity = key(dict(proposal, basis_evidence_ids=[]))
        return any(key(dict(p, basis_evidence_ids=[])) == identity for p in candidates(memory))

    def assigned(self, memory, tick):
        # A goal is deliberately not translated into one mandatory action.
        return ActionProposal(action="Sleep", rationale="Worker selects its own scoped next action").model_dump()

    def preferred(self, memory, tick):
        return self.assigned(memory, tick)

    def decision_view(self, memory, view, tick):
        objective = self.delivered_objective(memory, tick)
        view["delegation_version"] = VERSION
        view["decision_tick"] = tick
        view['objective_lifecycle'] = copy.deepcopy(self.worker_states.get(memory.actor, {'state': 'unassigned'}))
        view["delegated_objective"] = objective.model_dump() if objective else None
        view["eligible_candidates"] = [p for p in candidates(memory) if self.permits(memory, p, tick)]
        return view

    def progress_report(self, memory, cognition, tick, action):
        objective = self.delivered_objective(memory, tick)
        local = self.worker_states.get(memory.actor, {'state': 'unassigned'})
        claim = copy.deepcopy(cognition.objective_progress.get(memory.actor))
        if not claim or (claim['objective_id'], claim['revision']) != (local.get('objective_id'), local.get('revision')):
            claim = None
        if objective:
            state = claim['status'] if claim else 'active'
            if state == 'completed': state = 'completion_claimed'
            failed = action['proposal']['action'] != 'Sleep' and (not action.get('valid', True) or action.get('outcome') == 'FALSE')
            if failed and state != 'completion_claimed': state = 'blocked'
            changed_tick = local.get('changed_tick', tick) if local.get('state') == state and local.get('last_failure', False) == failed else tick
            self.worker_states[memory.actor] = local = dict(objective_id=objective.objective_id, revision=objective.revision,
                state=state, changed_tick=changed_tick, last_failure=failed)
        return {"version": VERSION, 'lifecycle_version': LIFECYCLE_VERSION,
                "objective_id": local.get('objective_id'), "revision": local.get('revision'),
                'state': local['state'], "report_tick": tick,
                "worker_claim": claim, "claim_is_verified_completion": False,
                "blocked_without_objective": objective is None and local['state'] != 'completion_claimed',
                'awaiting_coordinator_review': local['state'] == 'completion_claimed',
                "last_native_record": copy.deepcopy(action)}


class GoalCognition(Cognition):
    """Existing provider transport/budgets; separate role prompts and contracts."""
    def __init__(self, config, transcript_path):
        super().__init__(config, transcript_path)
        self.objective_progress = {}
        for role in ("worker_objectives_v2", "coordinator_objectives_v2"):
            self.prompt_hashes[role] = hashlib.sha256(system_instructions(role).encode()).hexdigest()

    async def coordinator(self, view, default):
        # Validate on the exact delivered snapshot, not live worker memories.
        return await self.validated_decision("coordinator_objectives_v2", "Coordinator", view,
            ObjectiveBatch.model_json_schema(), {"objectives": []},
            lambda raw: GoalOrganization.validate_snapshot(raw, view["tick"], view["workers"],
                {m["sender"]: m for m in view["delivered_reports"]}, view["issued_objectives"], view["objective_owners"],
                view.get('issued_cancellations', {})))

    async def worker(self, actor, view, preferred):
        objective = view.get("delegated_objective")
        if objective is None:
            awaiting_review = view.get('objective_lifecycle', {}).get('state') == 'completion_claimed'
            if not awaiting_review:
                self.objective_progress.pop(actor, None)
            return ActionProposal(action="Sleep", rationale="Completion claim awaits coordinator review" if awaiting_review
                                  else "No authorized live objective delivered").model_dump()
        objective = DelegatedObjective.model_validate(objective).model_dump()
        if (objective["worker"] != actor or view.get("actor") != actor
                or not objective["assigned_tick"] <= view["decision_tick"] <= objective["expires_tick"]):
            raise InvalidDecision("Worker objective actor or decision clock mismatch")
        # No suggested_action. The objective constrains scope, not next-action identity.
        visible = set(view.get("evidence_ids", []))
        for section in ("hosts", "reported_hosts"):
            for host in view.get(section, {}).values():
                visible.update(host.get("evidence_ids", []))
        visible.update(e["evidence_id"] for e in view.get("research_evidence", []))
        if not set(objective["supporting_evidence_ids"]) <= visible:
            raise InvalidDecision("Objective evidence has not reached this worker's private context")
        def validate(raw):
            result = ObjectiveWorkerDecision.model_validate(raw)
            progress = result.progress
            if ((progress.objective_id, progress.revision) != (objective["objective_id"], objective["revision"])
                    or not set(progress.basis_evidence_ids + result.action.basis_evidence_ids) <= visible):
                raise InvalidDecision("Worker report identity or visible citations differ from the delivered objective")
            self.objective_progress[actor] = dict(progress.model_dump(), decision_tick=view["decision_tick"])
            return result.action.model_dump()
        fallback = {"action": preferred, "progress": {"objective_id": objective["objective_id"],
            "revision": objective["revision"], "status": "uncertain", "summary": "Scripted worker waits; no goal planner qualified"}}
        return await self.validated_decision("worker_objectives_v2", actor, view,
            ObjectiveWorkerDecision.model_json_schema(), fallback, validate)
