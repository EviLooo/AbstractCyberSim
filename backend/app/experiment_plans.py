"""Planner contracts and paired trials, using the existing EpisodeConfig pipeline."""
import random
from typing import Literal

from pydantic import Field, model_validator

from backend.app.storage import digest
from packages.contracts.models import (
    StrictModel, EpisodeConfig, TeamConfig, CommunicationConfig, CognitionConfig,
)


class Organization(StrictModel):
    id: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=100)
    team: TeamConfig
    communication: CommunicationConfig
    cognition: CognitionConfig
    schedule_mode: Literal['per_worker', 'team_cap_one'] = 'per_worker'


class PlannedTest(StrictModel):
    id: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=100)
    environment: EpisodeConfig
    organizations: list[Organization] = Field(min_length=2, max_length=16)
    repetitions: int = Field(default=50, ge=1, le=1000)
    random_seed: int = Field(default=101, ge=0, le=2**32-1)

    @model_validator(mode='after')
    def unique_organizations(self):
        if len({o.id for o in self.organizations}) != len(self.organizations):
            raise ValueError('Organization IDs must be unique within each test')
        return self


class ExperimentPlan(StrictModel):
    schema_version: Literal['planner_v1'] = 'planner_v1'
    name: str = Field(default='Organization comparison', min_length=1, max_length=100)
    tests: list[PlannedTest] = Field(min_length=1, max_length=100)
    parallelism: int = Field(default=1, ge=1, le=16)

    @model_validator(mode='after')
    def bounded_jobs(self):
        if len({t.id for t in self.tests}) != len(self.tests):
            raise ValueError('Test IDs must be unique')
        if sum(t.repetitions * len(t.organizations) for t in self.tests) > 10000:
            raise ValueError('A plan supports at most 10,000 episodes')
        return self


def expand_plan(plan: ExperimentPlan):
    jobs = []
    for test in plan.tests:
        rng = random.Random(test.random_seed)
        seeds = rng.sample(range(2**32), test.repetitions)
        for trial, seed in enumerate(seeds):
            for organization in test.organizations:
                cfg = test.environment.model_dump()
                cfg.update(purpose='evaluation', name=f'{test.name[:50]} · {organization.name[:25]} · {trial+1}')
                cfg['team'] = organization.team.model_dump()
                cfg['cognition'] = organization.cognition.model_dump()
                cfg['communication'] = organization.communication.model_dump()
                cfg['communication']['seed'] = seed
                cfg['schedule'].update(seed=seed, mode=organization.schedule_mode)
                cfg['scenario']['world_seed'] = seed
                if cfg['scenario'].get('research'):
                    cfg['scenario']['research']['seed_namespaces'] = {'recipe': seed, 'event': seed}
                config = EpisodeConfig.model_validate(cfg).model_dump()
                identity = {'test_id': test.id, 'organization_id': organization.id, 'trial': trial, 'config': config}
                jobs.append({'job_id': digest(identity)[:24],
                             'pair_key': digest({'test': test.id, 'trial': trial, 'seed': seed}),
                             'replicate': trial, 'test_id': test.id, 'test_name': test.name,
                             'organization_id': organization.id, 'organization_name': organization.name,
                             'config': config})
    return {'name': plan.name, 'job_count': len(jobs), 'jobs': jobs,
            'parallelism': plan.parallelism, 'planner_spec': plan.model_dump(),
            'team_token_upper_bound': sum(j['config']['cognition']['max_team_tokens']
                for j in jobs if j['config']['cognition']['provider'] != 'scripted')}
