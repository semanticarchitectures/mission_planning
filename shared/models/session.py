from __future__ import annotations
from datetime import datetime
from uuid import uuid4
from typing import Optional, Literal
from pydantic import BaseModel, Field
from enum import Enum
from .base import AppBaseModel, ClassificationLevel


class SessionStatus(str, Enum):
    INITIATION = "INITIATION"
    MISSION_ANALYSIS = "MISSION_ANALYSIS"
    COA_DEVELOPMENT = "COA_DEVELOPMENT"
    COA_WARGAMING = "COA_WARGAMING"
    COA_COMPARISON = "COA_COMPARISON"
    COA_APPROVAL = "COA_APPROVAL"
    ORDERS_DEVELOPMENT = "ORDERS_DEVELOPMENT"
    APPROVED = "APPROVED"
    EXECUTED = "EXECUTED"
    CANCELLED = "CANCELLED"


class ApprovalEntry(AppBaseModel):
    entry_id: str = Field(default_factory=lambda: str(uuid4()))
    reviewer_id: str
    reviewer_role: str
    timestamp: datetime
    decision: Literal["APPROVE", "REJECT", "REQUEST_CHANGES"]
    comments: str = ""


class PlanningSession(AppBaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    classification: ClassificationLevel
    pip_id: str
    status: SessionStatus = SessionStatus.INITIATION
    mission_analysis_output: Optional[MissionAnalysisOutput] = None
    courses_of_action: list[CourseOfAction] = Field(default_factory=list)
    selected_coa_id: Optional[str] = None
    approved_opord: Optional[dict] = None
    fragords: list[FRAGORD] = Field(default_factory=list)
    approval_chain: list[ApprovalEntry] = Field(default_factory=list)
    created_by: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


# Forward references will be resolved after imports
from .mission_analysis import MissionAnalysisOutput
from .coa import CourseOfAction
from .fragord import FRAGORD

PlanningSession.model_rebuild()
