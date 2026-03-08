from __future__ import annotations
from datetime import datetime
from uuid import uuid4
from typing import Any, Optional
from pydantic import BaseModel, Field
from .base import AppBaseModel


class ReferenceDataRef(AppBaseModel):
    data_type: str
    record_id: str
    quality_score: float


class AlternativeOption(AppBaseModel):
    option_id: str = Field(default_factory=lambda: str(uuid4()))
    description: str
    score: float
    disqualifying_factors: list[str] = Field(default_factory=list)


class SATInputsObserved(AppBaseModel):
    constraints_in_scope: list[str] = Field(default_factory=list)
    restraints_in_scope: list[str] = Field(default_factory=list)
    reference_data_used: list[ReferenceDataRef] = Field(default_factory=list)
    prior_step_summary: str = ""


class SATEntry(AppBaseModel):
    step_id: str = Field(default_factory=lambda: str(uuid4()))
    agent_id: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    action: str

    # Level 1 — Perception
    inputs_observed: SATInputsObserved

    # Level 2 — Comprehension
    interpretation: str
    constraints_binding: list[str] = Field(default_factory=list)
    alternatives_evaluated: list[AlternativeOption] = Field(default_factory=list)
    selected_option_id: str = ""
    selection_rationale: str

    # Level 3 — Projection
    projected_outcome: str
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    risk_flags: list[str] = Field(default_factory=list)


class HumanOverride(AppBaseModel):
    step_id: str
    original: Any
    override: Any
    reason: str
    overridden_by: str
    timestamp: datetime


class AgentReasoningTrace(AppBaseModel):
    steps: list[SATEntry] = Field(default_factory=list)
    human_overrides: list[HumanOverride] = Field(default_factory=list)
