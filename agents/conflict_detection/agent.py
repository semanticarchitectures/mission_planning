"""Conflict Detection Agent - checks for COA and session conflicts."""

from typing import Optional
from pydantic import BaseModel
from datetime import timedelta
from agents.base import PlanningAgentBase, AgentResult
from shared.models import (
    CourseOfAction,
    PlannerGuidance,
    AgentReasoningTrace,
)
from shared.models.simulation import (
    ConflictDetectionResult,
    ConflictRecord,
)


class ConflictDetectionInput(BaseModel):
    """Input for conflict detection agent."""
    coa: CourseOfAction
    all_coas: list[CourseOfAction] = []


class ConflictDetectionAgent(PlanningAgentBase):
    """Agent for detecting conflicts between COAs within a session."""
    
    agent_id = "conflict_detection_v1"
    version = "0.1.0"
    
    SAME_AIRCRAFT_TIME_THRESHOLD_MINUTES = 30
    AIRPORT_TIME_OVERLAP_HOURS = 2.0
    
    async def run(
        self,
        context: ConflictDetectionInput,
        guidance: Optional[PlannerGuidance] = None
    ) -> AgentResult[ConflictDetectionResult]:
        """Detect conflicts for the given COA against others in the session."""
        
        coa = context.coa
        all_coas = context.all_coas
        conflicts = []
        
        # Check against other COAs in the same session
        for other_coa in all_coas:
            if other_coa.id == coa.id:
                continue
            
            # Conflict check 1: Same aircraft type and overlapping departure times
            if coa.aircraft_type == other_coa.aircraft_type and coa.legs and other_coa.legs:
                coa_dep_time = coa.legs[0].departure_time
                other_dep_time = other_coa.legs[0].departure_time
                
                time_diff = abs((coa_dep_time - other_dep_time).total_seconds()) / 60.0
                
                if time_diff <= self.SAME_AIRCRAFT_TIME_THRESHOLD_MINUTES:
                    conflicts.append(ConflictRecord(
                        conflict_type="same_aircraft_time",
                        other_coa_id=other_coa.id,
                        detail=f"Both COAs use {coa.aircraft_type} with departures {time_diff:.0f} min apart"
                    ))
        
        has_conflicts = len(conflicts) > 0
        confidence = 0.95
        
        sat_entry = self._make_sat_entry(
            agent_id=self.agent_id,
            action="conflict_detection",
            interpretation=f"Conflict analysis: {len(conflicts)} conflicts detected.",
            constraints_binding=[],
            alternatives=[],
            selected_option_id="conflict_free" if not has_conflicts else "conflicts_exist",
            selection_rationale=f"Compared against {len(all_coas) - 1} other COAs in session.",
            projected_outcome="No conflicts detected." if not has_conflicts else f"{len(conflicts)} conflicts identified.",
            confidence=confidence,
            risk_flags=[] if not has_conflicts else ["scheduling_conflict"],
        )
        
        output = ConflictDetectionResult(
            coa_id=coa.id,
            has_conflicts=has_conflicts,
            conflicts=conflicts,
            reasoning=AgentReasoningTrace(steps=[sat_entry])
        )
        
        return AgentResult(
            output=output,
            confidence=confidence,
            reasoning_trace=AgentReasoningTrace(steps=[sat_entry])
        )
