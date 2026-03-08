from __future__ import annotations
from datetime import datetime
from uuid import uuid4
from typing import Optional, Literal
from pydantic import BaseModel, Field, model_validator
from enum import Enum
from .base import AppBaseModel
from .reference_data import AircraftType


class COAStatus(str, Enum):
    DRAFT = "DRAFT"
    UNDER_WARGAME = "UNDER_WARGAME"
    WARGAMED = "WARGAMED"
    SELECTED = "SELECTED"
    REJECTED = "REJECTED"
    SUPERSEDED = "SUPERSEDED"


class MissionStatement(AppBaseModel):
    who: str
    what: str
    when: str
    where: str
    why: str


class CommandersIntent(AppBaseModel):
    purpose: str
    end_state: str
    accepted_risk: str


class MissionLeg(AppBaseModel):
    leg_number: int = Field(ge=1)
    departure_icao: str
    arrival_icao: str
    departure_time: datetime
    arrival_time: datetime
    altitude_ft: int
    airspeed_ktas: int
    distance_nm: float = Field(gt=0.0)
    fuel_burn_lbs: float = Field(ge=0.0)
    hazards: list[str] = Field(default_factory=list)
    special_requirements: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_leg_timing(self) -> MissionLeg:
        if self.arrival_time <= self.departure_time:
            raise ValueError("arrival_time must be after departure_time")
        return self


class MOPMeasures(AppBaseModel):
    actual_fuel_burn_lbs: Optional[float] = None
    actual_airspeed_ktas: Optional[float] = None
    actual_payload_fraction: Optional[float] = None
    fuel_stop_durations_min: list[float] = Field(default_factory=list)


class MOEMeasures(AppBaseModel):
    fuel_stop_achieved: Optional[bool] = None
    crew_rest_compliant: Optional[bool] = None
    all_clearances_obtained: Optional[bool] = None
    contingencies_triggered: list[str] = Field(default_factory=list)
    moe_scores: dict[str, float] = Field(default_factory=dict)


class MOSMeasures(AppBaseModel):
    on_time_arrival: Optional[bool] = None
    arrival_delta_minutes: Optional[float] = None
    payload_delivered: Optional[bool] = None
    mission_abort: bool = False
    all_pip_constraints_met: Optional[bool] = None
    all_pip_restraints_honored: Optional[bool] = None


class COAMeasures(AppBaseModel):
    mop: MOPMeasures = Field(default_factory=MOPMeasures)
    moe: MOEMeasures = Field(default_factory=MOEMeasures)
    mos: MOSMeasures = Field(default_factory=MOSMeasures)


class COAScore(AppBaseModel):
    total_score: float = 0.0
    criterion_scores: dict[str, float] = Field(default_factory=dict)
    ranked_position: Optional[int] = None
    recommendation: str = ""


class COARevision(AppBaseModel):
    revision_id: str = Field(default_factory=lambda: str(uuid4()))
    version: int
    changed_by: str
    changed_at: datetime
    change_summary: str


class CourseOfAction(AppBaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    session_id: str
    designator: str = "COA_A"
    version: int = 1
    status: COAStatus = COAStatus.DRAFT
    situation_oe_description: str = ""
    situation_adversary_assessment: str = ""
    situation_friendly_forces: str = ""
    mission: Optional[MissionStatement] = None
    commanders_intent: Optional[CommandersIntent] = None
    concept_of_operations: str = ""
    tasks_to_subordinates: list[Task] = Field(default_factory=list)
    logistics_concept: str = ""
    fuel_plan_summary: str = ""
    aircraft_type: Optional[AircraftType] = None
    tail_number: Optional[str] = None
    crew_id: Optional[str] = None
    legs: list[MissionLeg] = Field(default_factory=list)
    risk_level: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "MEDIUM"
    risk_summary: str = ""
    measures: COAMeasures = Field(default_factory=COAMeasures)
    coa_score: COAScore = Field(default_factory=COAScore)
    agent_reasoning: Optional[AgentReasoningTrace] = None
    created_by: Literal["HUMAN", "AGENT", "COLLABORATIVE"] = "AGENT"
    revision_history: list[COARevision] = Field(default_factory=list)


# Forward references
from .mission_analysis import Task
from .reasoning import AgentReasoningTrace

CourseOfAction.model_rebuild()
