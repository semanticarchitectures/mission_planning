from __future__ import annotations
from datetime import datetime
from uuid import uuid4
from typing import Optional, Literal, Any
from pydantic import BaseModel, Field
from .base import AppBaseModel
from .coa import COAMeasures


class SimulationEvent(AppBaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid4()))
    timestamp: datetime
    event_type: str
    description: str
    leg_number: Optional[int] = None


class AnomalyRecord(AppBaseModel):
    anomaly_id: str = Field(default_factory=lambda: str(uuid4()))
    anomaly_type: str
    description: str
    injected_at_leg: Optional[int] = None
    severity: Literal["LOW", "MEDIUM", "HIGH"]


class TestFailure(AppBaseModel):
    failure_id: str = Field(default_factory=lambda: str(uuid4()))
    criterion: str
    expected: Any
    actual: Any
    message: str


class SimulationResult(AppBaseModel):
    coa_id: str
    coa_version: int
    run_id: str = Field(default_factory=lambda: str(uuid4()))
    scenario_id: str
    outcome: Literal["SUCCESS", "PARTIAL", "FAILURE"]
    events: list[SimulationEvent] = Field(default_factory=list)
    measures: COAMeasures
    anomalies_injected: list[AnomalyRecord] = Field(default_factory=list)
    pass_result: bool
    failures: list[TestFailure] = Field(default_factory=list)
    simulated_at: datetime = Field(default_factory=datetime.utcnow)


# Phase 3 Models

class CrewViolation(AppBaseModel):
    """Represents a crew scheduling violation."""
    violation_type: str  # "duty_day_exceeded", "crew_rest_violated", "max_flight_time_exceeded", "qualification_mismatch"
    leg_id: str
    detail: str


class CrewSchedulingResult(AppBaseModel):
    """Result of crew scheduling analysis."""
    coa_id: str
    is_feasible: bool
    violations: list[CrewViolation] = Field(default_factory=list)
    crew_duty_hours: float
    crew_rest_required_hours: float
    reasoning: Any  # AgentReasoningTrace


class RiskAssessmentResult(AppBaseModel):
    """Result of risk assessment for a COA."""
    coa_id: str
    overall_risk_score: float  # 0-100
    risk_level: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    risk_factors: dict[str, float]  # factor_name -> score
    mitigations: list[str] = Field(default_factory=list)
    reasoning: Any  # AgentReasoningTrace


class ConflictRecord(AppBaseModel):
    """A conflict between COAs or sessions."""
    conflict_type: str  # "same_aircraft_time", "airport_conflict", etc.
    other_coa_id: Optional[str] = None
    other_session_id: Optional[str] = None
    detail: str


class ConflictDetectionResult(AppBaseModel):
    """Result of conflict detection analysis."""
    coa_id: str
    has_conflicts: bool
    conflicts: list[ConflictRecord] = Field(default_factory=list)
    reasoning: Any  # AgentReasoningTrace


class ScoredCOA(AppBaseModel):
    """A COA with its evaluation scores."""
    coa_id: str
    final_score: float
    criterion_scores: dict[str, float]
    rank: int


class COAComparisonReport(AppBaseModel):
    """Report comparing and scoring all COAs in a session."""
    session_id: str
    scored_coas: list[ScoredCOA] = Field(default_factory=list)
    recommended_coa_id: Optional[str] = None
    comparison_narrative: str = ""
    reasoning: Any  # AgentReasoningTrace
