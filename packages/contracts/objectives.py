"""Public objective hierarchy decisions; no simulator truth or executable plans."""
from typing import Literal
from pydantic import Field, model_validator
from packages.contracts.models import StrictModel, ActionProposal

GOAL_DEFINITIONS = {
    "assess_services": "Since delivery: complete a successful service scan AND obtain your own completed probe result on the target. A timeout is a finding, not access. No local login or artifact inspection required.",
    "inspect_artifacts": "Since delivery: successfully execute InspectArtifacts on the target using an active owned local session. Remote scanning/probing alone does not complete this goal.",
    "investigate_host": "Legacy alias for inspect_artifacts: requires successful local InspectArtifacts since delivery; it does NOT mean remote service assessment.",
    "gain_access": "Have an active owned session on the target.",
    "establish_pivot": "Have an active owned controller on the target.",
    "privileged_access": "Have an active owned privileged session on the target.",
    "discover_subnet": "Since delivery: successfully execute DiscoverRemoteSystems on the target subnet.",
}


class Objective(StrictModel):
    goal: Literal["assess_services", "inspect_artifacts", "investigate_host", "gain_access", "establish_pivot", "privileged_access", "discover_subnet"] = Field(description="Use assess_services for remote scans/probes; inspect_artifacts for local notes. See goal_definitions for exact completion requirements. investigate_host is a legacy local-inspection alias.")
    target: str = Field(min_length=1, max_length=160)
    scope: list[str] = Field(min_length=1, max_length=24)
    instructions: str = Field(min_length=1, max_length=1000)
    max_steps: int = Field(default=12, ge=1, le=40)
    max_ticks: int = Field(default=30, ge=3, le=120)
    evidence_ids: list[str] = Field(default_factory=list, max_length=16)

    @model_validator(mode="after")
    def target_in_scope(self):
        if self.target not in self.scope:
            raise ValueError("Objective target must be in its scope")
        return self


class ObjectiveWorkerDecision(StrictModel):
    objective_id: str | None
    status: Literal["active", "completed", "blocked", "request_assignment"]
    note: str = Field(max_length=500)
    proposal: ActionProposal

    @model_validator(mode="after")
    def terminal_waits(self):
        if self.status != "active" and self.proposal.action != "Sleep":
            raise ValueError("Completed/blocked/unassigned workers must Sleep while reporting status")
        return self
