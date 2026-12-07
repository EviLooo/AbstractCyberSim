"""Bounded delegated goals. Leader state uses delivered reports, never worker memory."""
import copy
import json

from packages.contracts.objectives import Objective, GOAL_DEFINITIONS


def sleep(reason):
    return {"action": "Sleep", "rationale": reason}


def aliases(view):
    """Only address/name associations already present in this permitted view."""
    groups = []
    for section in ("hosts", "reported_hosts"):
        for hostid, host in view.get(section, {}).items():
            fields = host.get("fields", {})
            values = {hostid, fields.get("System info", {}).get("Hostname")}
            values.update(str(i["IP Address"]) for i in fields.get("Interface", []) if i.get("IP Address"))
            groups.append(values - {None})
    for record in view.get("research_evidence", []):
        for lead in record.get("leads", []) + ([record["lead"]] if record.get("lead") else []):
            groups.append({v for v in (lead.get("hostname"), lead.get("address")) if v})
    result = {}
    # Transitively combine overlapping address/hostname records.
    for group in groups:
        merged = set(group)
        for value in group:
            merged.update(result.get(value, ()))
        for value in merged:
            result[value] = merged
    return result


def in_scope(proposal, objective, view):
    if proposal["action"] == "Sleep":
        return True
    target = proposal.get("target")
    names = aliases(view)
    return bool(({target} | names.get(target, set())) & set(objective["scope"]))


def achieved(objective, view, history, since):
    names = aliases(view)
    target = objective["target"]
    targets = {target} | names.get(target, set())
    sessions = [s for s in view.get("native", {}).get("sessions", [])
                if s["active"] and s["hostname"] in targets]
    goal = objective["goal"]
    if goal == "gain_access":
        return bool(sessions)
    if goal == "establish_pivot":
        return any(s["controller"] for s in sessions)
    if goal == "privileged_access":
        return any(s["privileged"] for s in sessions)
    if goal == "assess_services":
        scanned = any(r["proposal"]["action"] == "DiscoverNetworkServices" and r["proposal"].get("target") in targets
                      and r.get("observed_tick", 0) >= since and r.get("valid") and r.get("outcome") == "TRUE"
                      and not r.get("remaining_ticks", 0) for r in history)
        probed = any(r.get("kind") == "probe" and r.get("host") in targets
                     and r.get("origin") == view.get("actor") and r.get("source") == "self_observed"
                     and r.get("observed_tick", -1) >= since for r in view.get("research_evidence", []))
        return scanned and probed
    action = "InspectArtifacts" if goal in ("investigate_host", "inspect_artifacts") else "DiscoverRemoteSystems"
    return any(r["proposal"]["action"] == action and r["proposal"].get("target") in targets
               and r.get("observed_tick", 0) >= since and r.get("valid")
               and r.get("outcome") == "TRUE" and not r.get("remaining_ticks", 0)
               for r in history)


class ObjectiveHierarchy:
    VERSION = "2.1"
    forward_session_reports = True

    @staticmethod
    def empty_decision():
        return {}
    def __init__(self, review_ticks):
        self.review_ticks = review_ticks
        self.issued = {}
        self.workers = {}
        self.last_review = None
        self.last_signature = None
        self.events = []

    def coordinator_view(self, base, tick):
        # Issued intentions are known to their issuer; completion is known only
        # through reports. Never read self.workers here.
        result = dict(base, hierarchy_mode="objectives_v2", issued_objectives=copy.deepcopy(self.issued), goal_definitions=GOAL_DEFINITIONS,
                      previous_validation_error=getattr(self, "coordinator_error", None))
        signatures = []
        for report in base["delivered_reports"]:
            p = report["payload"]
            facts = [{k: v for k, v in r.items() if k not in
                      {"evidence_id", "observed_tick", "received_tick", "age", "stale"}}
                     for r in p.get("research_evidence", [])]
            signatures.append([report["sender"], p.get("known"), p.get("sessions"),
                               p.get("possessed_tokens"), facts,
                               {k: p.get("objective_status", {}).get(k) for k in ("objective_id", "status")}])
        signature = json.dumps(signatures, sort_keys=True)
        review = bool(base["delivered_reports"]) and (self.last_review is None or
                 tick - self.last_review >= self.review_ticks or signature != self.last_signature)
        return result, review, signature

    def reviewed(self, tick, signature):
        self.last_review, self.last_signature = tick, signature
        self.events.append({"type": "coordinator_review", "tick": tick})

    def issue(self, tasks, reports, mission_targets, tick):
        result = {}
        visible = set(mission_targets)
        evidence = set()
        for report in reports:
            for values in report["payload"].get("known", {}).values():
                visible.update(values)
            evidence.update(report.get("evidence_ids", []))
        for actor, raw in tasks.items():
            objective = Objective.model_validate(raw).model_dump()
            if not set(objective["scope"]) <= visible or not set(objective["evidence_ids"]) <= evidence:
                raise ValueError("Objective scope/citations must come from delivered reports or public mission targets")
            old = self.issued.get(actor)
            latest = next((r["payload"].get("objective_status", {}) for r in reports if r["sender"] == actor), {})
            # Retaining an active objective is explicit: omit that worker. Do not
            # resend identical tasks each review or refresh their original limit.
            same_goal = old and {k: v for k, v in old["objective"].items() if k != "evidence_ids"} == {k: v for k, v in objective.items() if k != "evidence_ids"}
            if same_goal and tick <= old["expires_tick"] and not (
                    latest.get("objective_id") == old["id"] and latest.get("status") in {"completed", "blocked", "expired", "exhausted"}):
                # Additional delivered intel must not reset a retained goal's
                # identity, deadline or worker action allowance. Its repeated
                # objective envelope is ignored by lifecycle handling, while
                # normal verified evidence delivery still imports the new IDs.
                fresh = [eid for eid in objective["evidence_ids"] if eid not in old.get("forwarded_evidence_ids", old["evidence_ids"])]
                if fresh:
                    old["forwarded_evidence_ids"] = list(dict.fromkeys(old.get("forwarded_evidence_ids", old["evidence_ids"]) + fresh))
                    result[actor] = dict(copy.deepcopy(old), evidence_ids=fresh)
                    self.events.append({"type": "objective_intel", "tick": tick, "actor": actor, "objective_id": old["id"], "evidence_ids": fresh})
                continue
            task = {"id": f"objective:{actor}:{tick}", "objective": objective,
                    "issued_tick": tick, "expires_tick": tick + objective["max_ticks"],
                    "evidence_ids": objective["evidence_ids"]}
            self.issued[actor] = copy.deepcopy(task)
            result[actor] = task
            self.events.append({"type": "objective_issued", "tick": tick, "actor": actor, **copy.deepcopy(task)})
        return result

    def worker_context(self, memory, tick, mission, budget):
        actor = memory.actor
        state = self.workers.setdefault(actor, {"objective_id": None, "status": "request_assignment", "steps": 0, "note": "No delivered objective"})
        for message in memory.inbox:
            if message["sender"] != "Coordinator" or message["kind"] != "objective":
                continue
            task = message["payload"]
            if task["issued_tick"] > state.get("issued_tick", -1):
                state.pop("validation_error", None)
                state.update(objective_id=task["id"], task=copy.deepcopy(task), issued_tick=task["issued_tick"],
                             received_tick=message["resolved_tick"], status="active", steps=0, note="Objective delivered")
        view = memory.public_view(mission, budget)
        task = state.get("task")
        if task and state["status"] == "active":
            if tick > task["expires_tick"]:
                state.update(status="expired", note="Objective deadline expired")
            elif achieved(task["objective"], view, memory.history, state["received_tick"]):
                state.update(status="completed", note="Objective completion observed locally")
            elif state["steps"] >= task["objective"]["max_steps"] and not memory.view.get("pending_action"):
                state.update(status="exhausted", note="Objective action allowance exhausted")
        if task:
            state["completion_requirement"] = GOAL_DEFINITIONS[task["objective"]["goal"]]
            state["steps_remaining"] = max(0, task["objective"]["max_steps"] - state["steps"])
            state["ticks_remaining"] = max(0, task["expires_tick"] - tick)
        view.update(hierarchy_mode="objectives_v2", objective_state=copy.deepcopy(state))
        return view

    def permits_candidate(self, proposal, view):
        return in_scope(proposal, view["objective_state"]["task"]["objective"], view)

    def visible_evidence(self, memory):
        return {r["evidence_id"] for r in memory.research_evidence} | set(memory.evidence_ids())

    def after_observe(self, memory, tick, mission, budget, action):
        self.worker_context(memory, tick, mission, budget)

    def report_payload(self, actor):
        return {"objective_status": self.report(actor)}

    def accept(self, actor, decision, view, memory=None):
        state = self.workers[actor]
        if decision["objective_id"] != state["objective_id"] or state["status"] != "active":
            return "Worker decision does not reference an active delivered objective"
        if decision["status"] == "request_assignment":
            return "An active objective must be completed or reported blocked before requesting work"
        if decision["status"] == "completed" and not achieved(state["task"]["objective"], view, view.get("history", []), state["received_tick"]):
            return "Objective completion has not been observed locally"
        if not in_scope(decision["proposal"], state["task"]["objective"], view):
            return "Worker action target is outside the delivered objective scope"
        if decision["proposal"]["action"] != "Sleep":
            state["steps"] += 1
        state.update(status=decision["status"], note=decision["note"])
        if decision.get("validation_error"):
            state["validation_error"] = decision["validation_error"]
        return None

    def report(self, actor):
        state = self.workers.get(actor, {})
        result = {k: copy.deepcopy(state.get(k)) for k in ("objective_id", "status", "steps", "note", "validation_error")}
        if state.get("task"):
            result.update(objective=copy.deepcopy(state["task"]["objective"]),
                          expires_tick=state["task"]["expires_tick"])
        return result

    def scripted_tasks(self, reports, tick):
        """Convert delivered ranked options to goals, never to forced action plans."""
        result, allocated = {}, set()
        for report in reports:
            actor, payload = report["sender"], report["payload"]
            old = self.issued.get(actor)
            status = payload.get("objective_status", {})
            if old and tick <= old["expires_tick"] and not (status.get("objective_id") == old["id"] and status.get("status") in {"completed", "blocked", "expired", "exhausted"}):
                allocated.add(old["objective"]["target"])
                continue
            if payload.get("pending_action"):
                continue
            for p in payload.get("candidates", []):
                if p["action"] == "Sleep" or p.get("target") in allocated:
                    continue
                target = p["target"]
                goal = {"InspectArtifacts": "inspect_artifacts", "PrivilegeEscalate": "privileged_access",
                        "EstablishPivot": "establish_pivot", "DiscoverRemoteSystems": "discover_subnet"}.get(p["action"], "gain_access")
                scope = [target] + [s["hostname"] for s in payload.get("sessions", []) if s["active"]]
                result[actor] = Objective(goal=goal, target=target, scope=list(dict.fromkeys(scope)),
                    instructions="Pursue this objective using your own observations and decisions. Report completion or blockage.",
                    evidence_ids=report.get("evidence_ids", [])[-16:]).model_dump()
                allocated.add(target)
                break
        return result
