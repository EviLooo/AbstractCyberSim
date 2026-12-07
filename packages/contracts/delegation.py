"""Experimental goal contracts. Native ActionProposal remains unchanged."""
from typing import Literal
from pydantic import Field, model_validator
from packages.contracts.models import StrictModel, ActionProposal

VERSION = "hierarchy_objective_delegation_v2"
LIFECYCLE_VERSION = "hierarchy_goal_lifecycle_v1"


class ObjectiveScope(StrictModel):
    # Explicit observed names/addresses/subnets, never a hidden route or wildcard.
    targets: list[str] = Field(min_length=1, max_length=16)
    source_hosts: list[str] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def bounded_identifiers(self):
        for values in (self.targets, self.source_hosts):
            if len(values) != len(set(values)) or any(not v.strip() or len(v) > 100 or "*" in v for v in values):
                raise ValueError("Scope requires unique, nonempty, bounded observed identifiers")
        return self


class DelegatedObjective(StrictModel):
    version: Literal["hierarchy_objective_delegation_v2"] = VERSION
    objective_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    revision: int = Field(ge=1, le=1000)
    worker: str = Field(pattern=r"^Red_[0-7]$")
    goal: str = Field(min_length=1, max_length=500)
    allowed_scope: ObjectiveScope
    supporting_evidence_ids: list[str] = Field(min_length=1, max_length=16)
    assigned_tick: int = Field(ge=1)
    expires_tick: int = Field(ge=2)
    completion_criteria: str = Field(min_length=1, max_length=500)
    report_every_decision: Literal[True] = True

    @model_validator(mode="after")
    def bounded_lifetime(self):
        if not self.assigned_tick < self.expires_tick <= self.assigned_tick + 50:
            raise ValueError("Objective lifetime must be 1..50 ticks")
        if len(set(self.supporting_evidence_ids)) != len(self.supporting_evidence_ids):
            raise ValueError("Repeated objective citations")
        return self


class ObjectiveCancellation(StrictModel):
    version: Literal["hierarchy_objective_delegation_v2"] = VERSION
    objective_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    worker: str = Field(pattern=r"^Red_[0-7]$")
    revision: int = Field(ge=1, le=1000)
    assigned_tick: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=500)


class ObjectiveBatch(StrictModel):
    objectives: list[DelegatedObjective] = Field(max_length=8)
    cancellations: list[ObjectiveCancellation] = Field(default_factory=list, max_length=8)


class ObjectiveProgress(StrictModel):
    objective_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    revision: int = Field(ge=1, le=1000)
    status: Literal["progress", "completed", "uncertain", "blocked"]
    summary: str = Field(min_length=1, max_length=500)
    basis_evidence_ids: list[str] = Field(default_factory=list, max_length=16)


class ObjectiveWorkerDecision(StrictModel):
    action: ActionProposal
    progress: ObjectiveProgress
