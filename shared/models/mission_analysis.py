from __future__ import annotations
from datetime import datetime
from uuid import uuid4
from typing import Optional, Literal
from pydantic import BaseModel, Field
from enum import Enum
from .base import AppBaseModel
from .pip import Constraint, Restraint


class CCIRType(str, Enum):
    PIR = "PIR"
    FFIR = "FFIR"
    EEI = "EEI"


class CCIR(AppBaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    ccir_type: CCIRType
    question: str
    associated_decision_point: str
    current_answer: Optional[str] = None
    answered_at: Optional[datetime] = None


class Task(AppBaseModel):
    task_id: str = Field(default_factory=lambda: str(uuid4()))
    description: str
    task_type: Literal["SPECIFIED", "IMPLIED", "ESSENTIAL"]
    assigned_to: Optional[str] = None


class EvalCriterion(AppBaseModel):
    criterion_id: str = Field(default_factory=lambda: str(uuid4()))
    description: str
    weight: float = Field(default=0.0, ge=0.0, le=1.0)
    measurement_approach: str


class MissionAnalysisOutput(AppBaseModel):
    session_id: str
    specified_tasks: list[Task] = Field(default_factory=list)
    implied_tasks: list[Task] = Field(default_factory=list)
    essential_tasks: list[Task] = Field(default_factory=list)
    constraints: list[Constraint] = Field(default_factory=list)
    restraints: list[Restraint] = Field(default_factory=list)
    ccirs: list[CCIR] = Field(default_factory=list)
    facts: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    problem_statement: str = ""
    coa_evaluation_criteria: list[EvalCriterion] = Field(default_factory=list)
    agent_reasoning: Optional[AgentReasoningTrace] = None
    confirmed_by: Optional[str] = None
    confirmed_at: Optional[datetime] = None


# Forward reference resolved after imports
from .reasoning import AgentReasoningTrace

MissionAnalysisOutput.model_rebuild()
