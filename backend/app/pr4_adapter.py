"""PR #4 semantics on the shared runtime, cognition budgets and checkpoints.

Original organization/contract source: 754ba77c52ac29a77d38e99eb53f3b5f1bd6f89c.
Claims remain claims; cancellation, revisions and scope use the upstream gates.
"""
import copy
from types import SimpleNamespace

from backend.app.pr4_hierarchy import GoalOrganization, target_in_scope, visible_ids
from backend.app.objectives import ObjectiveHierarchy, achieved, sleep
from packages.contracts.delegation import DelegatedObjective, ObjectiveBatch, ObjectiveWorkerDecision
from packages.contracts.objectives import GOAL_DEFINITIONS


def scope_memory(view):
    return SimpleNamespace(hosts=view.get("hosts", {}), reported_hosts=view.get("reported_hosts", {}))


class PR4Hierarchy:
    VERSION = "pr4-adapted-1.0"
    forward_session_reports = False

    @staticmethod
    def empty_decision():
        return {"objectives":[],"cancellations":[]}

    def __init__(self, config, actors):
        # Avoid recursively selecting this adapter inside upstream's Organization
        # base constructor. The original organization never selects its own mode.
        base = config.model_copy(deep=True)
        base.team.hierarchy_mode = "action_v1"
        self.org = GoalOrganization(base, actors)
        self.org.REVIEW_INTERVAL = config.team.coordinator_review_ticks
        self.events = []
        self.progress = {}
        self.reports = {}
        self.protocol_blocks = {}
        self.baseline_tasks = {}
        self.delivered_for_display = {}
        self.activation_ticks = {}
        self.baseline_planner = ObjectiveHierarchy(config.team.coordinator_review_ticks)

    @property
    def issued(self):
        return {a: copy.deepcopy(t) for a,t in self.org.issued_objectives.items()}

    def coordinator_view(self, base, tick):
        delivered = [m for m in base["delivered_reports"] if
                     m["sender"] not in self.org.reports or m["created_tick"] > self.org.reports[m["sender"]]["created_tick"]]
        view = self.org.coordinator_view(delivered, tick)
        view.update(hierarchy_mode="pr4_v2", mission=base["mission"],
                    previous_validation_error=getattr(self, "coordinator_error", None))
        if "catalog" in base:
            view["catalog"] = base["catalog"]
        return view, bool(self.org.review_reasons), None

    def reviewed(self, tick, signature):
        self.org.last_review_tick = tick
        self.events.append({"type":"coordinator_review", "tick":tick})

    def scripted_tasks(self, reports, tick):
        # Diagnostic baseline adaptation, not an upstream qualified planner.
        # It consumes the same delivered local ranking as the existing baseline.
        old = {}
        for actor, objective in self.org.issued_objectives.items():
            state = self.org.coordinator_states.get(actor, {})
            if tick <= objective["expires_tick"] and state.get("state") not in ("completion_claimed", "cancelled", "expired", "blocked"):
                old[actor] = {"objective": {"target":objective["allowed_scope"]["targets"][0]},
                              "id":objective["objective_id"], "expires_tick":objective["expires_tick"]}
        self.baseline_planner.issued = old
        chosen = self.baseline_planner.scripted_tasks(reports, tick)
        batch = {"objectives":[], "cancellations":[]}
        for actor, goal in chosen.items():
            report = next(r for r in reports if r["sender"]==actor)
            sources = [s["hostname"] for s in report["payload"]["sessions"] if s["active"] and s["controller"]]
            if not sources or not report["evidence_ids"]:
                continue
            revision = max(self.org.issued_objectives.get(actor, {}).get("revision", 0),
                           self.org.issued_cancellations.get(actor, {}).get("revision", 0)) + 1
            identity = "baseline_"+actor
            objective = DelegatedObjective(objective_id=identity,revision=revision,worker=actor,
                goal="Pursue " + goal["goal"] + " on " + goal["target"],
                allowed_scope={"targets":goal["scope"],"source_hosts":sources},
                supporting_evidence_ids=report["evidence_ids"][-16:],assigned_tick=tick,
                expires_tick=tick+30,completion_criteria=GOAL_DEFINITIONS[goal["goal"]]).model_dump()
            self.baseline_tasks[(identity, revision)] = goal
            batch["objectives"].append(objective)
        return batch

    def issue(self, tasks, reports, mission_targets, tick):
        # Shared cognition has already validated this snapshot. Revalidate at
        # the organization gate, including test/mocked-provider bindings.
        validated = self.org.validate_objectives(tasks, tick)
        result, _ = self.org.admit_hierarchy_assignments(validated, tick)
        for actor, command in result.items():
            record = command.get("objective", command.get("cancellation"))
            self.events.append({"type":"objective_issued" if "objective" in command else "objective_cancelled",
                                "tick":tick,"actor":actor,"id":record["objective_id"],"revision":record["revision"]})
        return result

    def worker_context(self, memory, tick, mission, budget):
        view = self.org.decision_view(memory, memory.public_view(mission,budget), tick)
        view["hierarchy_mode"] = "pr4_v2"
        objective = view["delegated_objective"]
        if objective:
            self.delivered_for_display[memory.actor] = copy.deepcopy(objective)
            key = (memory.actor,objective["objective_id"],objective["revision"])
            self.activation_ticks.setdefault(key,tick)
        local = self.org.worker_states.get(memory.actor, {})
        identity = (objective["objective_id"],objective["revision"]) if objective else None
        blocked = self.protocol_blocks.get(memory.actor)
        if objective and blocked and blocked[:2] != identity:
            self.protocol_blocks.pop(memory.actor,None)
            blocked = None
        state = self.report(memory.actor)
        state["status"] = "active" if objective and not blocked else state["status"]
        if not objective and state["status"] == "active":
            state["status"] = "request_assignment"
        state["task"] = {"objective":state.get("objective",{})}
        view["objective_state"] = state
        if objective and (objective["objective_id"],objective["revision"]) in self.baseline_tasks:
            goal = self.baseline_tasks[(objective["objective_id"],objective["revision"])]
            view["scripted_completion_observed"] = achieved(goal,view,memory.history,self.activation_ticks[(memory.actor,*identity)])
        return view

    def permits_candidate(self, proposal, view):
        if proposal["action"] == "Sleep":
            return True
        objective = view.get("delegated_objective")
        if not objective:
            return False
        # The upstream decision_view has already checked full native eligibility
        # and source scope. Never reintroduce candidates removed by that gate.
        from backend.app.policies import key
        identity = key(dict(proposal,basis_evidence_ids=[]))
        return any(key(dict(p,basis_evidence_ids=[]))==identity for p in view["eligible_candidates"])

    def visible_evidence(self, memory):
        return visible_ids(memory)

    def accept(self, actor, decision, view, memory=None):
        objective = view.get("delegated_objective")
        if not objective:
            return "No live PR #4 objective delivered"
        progress = decision.get("pr4_progress", {})
        if (progress.get("objective_id"),progress.get("revision")) != (objective["objective_id"],objective["revision"]):
            return "PR #4 worker objective identity or revision differs"
        if not self.org.permits(memory,decision["proposal"],view["decision_tick"]):
            return "PR #4 scope, source, session or evidence gate rejected the action"
        self.progress[actor] = dict(copy.deepcopy(progress),decision_tick=view["decision_tick"])
        if decision.get("validation_error"):
            self.protocol_blocks[actor] = (objective["objective_id"],objective["revision"],decision["validation_error"])
        return None

    def after_observe(self, memory, tick, mission, budget, action):
        objective = self.org.delivered_objective(memory,tick)
        if objective:
            self.delivered_for_display[memory.actor] = copy.deepcopy(objective.model_dump())
            self.activation_ticks.setdefault((memory.actor,objective.objective_id,objective.revision),tick)
        self.reports[memory.actor] = self.org.progress_report(memory,SimpleNamespace(objective_progress=self.progress),tick,action)

    def report(self, actor):
        local = self.org.worker_states.get(actor,{"state":"unassigned"})
        objective = self.org.issued_objectives.get(actor)
        # Display only the objective whose delivery the worker acknowledged;
        # never expose an in-transit replacement as the worker's current goal.
        if objective and (objective["objective_id"],objective["revision"]) != (local.get("objective_id"),local.get("revision")):
            objective = None
        # Old revisions can remain active while a new one is in transit.
        if objective is None:
            objective = getattr(self,"delivered_for_display",{}).get(actor)
        status = local.get("state","unassigned")
        status = "request_assignment" if status=="unassigned" else status
        result = {"objective_id":f"{local['objective_id']}@{local['revision']}" if local.get("objective_id") else None,
                  "status":status,"steps":None,"note":self.progress.get(actor,{}).get("summary", "Waiting for delivered goal or review")}
        if objective:
            result.update(expires_tick=objective["expires_tick"],objective={
                "goal":"flexible_goal","target":", ".join(objective["allowed_scope"]["targets"]),
                "scope":objective["allowed_scope"]["targets"],"instructions":objective["goal"],
                "completion_criteria":objective["completion_criteria"],"max_steps":None})
        if actor in self.protocol_blocks:
            result.update(status="blocked",validation_error=self.protocol_blocks[actor][2])
        return result

    def report_payload(self, actor):
        return {"objective_status":self.report(actor),"objective_progress":copy.deepcopy(self.reports.get(actor,{}))}


async def coordinator_decision(cognition, view, default):
    return await cognition.validated_decision("coordinator_objectives_v2","Coordinator",view,
        ObjectiveBatch.model_json_schema(),default,
        lambda raw: _validate_batch(raw,view))


def _validate_batch(raw,view):
    GoalOrganization.validate_snapshot(raw,view["tick"],view["workers"],
        {m["sender"]:m for m in view["delivered_reports"]},view["issued_objectives"],
        view["objective_owners"],view.get("issued_cancellations",{}))
    return ObjectiveBatch.model_validate(raw).model_dump()


async def worker_decision(cognition,actor,view,preferred):
    from backend.app.providers import InvalidDecision, sanitize_proposal
    objective = view["delegated_objective"]
    visible = {e for section in ("hosts","reported_hosts") for h in view.get(section,{}).values() for e in h.get("evidence_ids",[])}
    visible.update(e["evidence_id"] for e in view.get("research_evidence",[]))
    supplied = {k:v for k,v in view.items() if k not in ("objective_state","scripted_completion_observed")}
    progress = {"objective_id":objective["objective_id"],"revision":objective["revision"],
                "status":"completed" if view.get("scripted_completion_observed") else "progress" if preferred["action"]!="Sleep" else "blocked",
                "summary":"Diagnostic baseline uses its local observations.","basis_evidence_ids":[]}
    fallback = {"action":sleep("Objective completion claimed") if progress["status"]=="completed" else preferred,"progress":progress}
    def validate(raw):
        if not isinstance(raw,dict):
            raise InvalidDecision("Return action and progress objects")
        raw["action"] = sanitize_proposal(raw.get("action"),visible)
        result = ObjectiveWorkerDecision.model_validate(raw)
        if (result.progress.objective_id,result.progress.revision)!=(objective["objective_id"],objective["revision"]):
            raise InvalidDecision("Use the exact delivered PR #4 objective_id and revision")
        if not set(result.progress.basis_evidence_ids+result.action.basis_evidence_ids)<=visible:
            raise InvalidDecision("Progress and action citations must be locally visible")
        return {"objective_id":f"{objective['objective_id']}@{objective['revision']}",
                "status":result.progress.status,"note":result.progress.summary,
                "proposal":result.action.model_dump(),"pr4_progress":result.progress.model_dump()}
    try:
        return await cognition.validated_decision("worker_objectives_v2",actor,supplied,
            ObjectiveWorkerDecision.model_json_schema(),fallback,validate)
    except InvalidDecision as exc:
        return {"proposal":sleep("Invalid PR #4 decision; waiting for coordinator review"),
                "pr4_progress":dict(progress,status="blocked",summary="Worker decision remained invalid after correction"),
                "validation_error":str(exc)[:1500]}
