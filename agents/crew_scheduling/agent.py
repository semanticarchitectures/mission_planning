"""Crew Scheduling Agent - validates crew rest and duty day requirements."""

from typing import Optional
from pydantic import BaseModel
from agents.base import PlanningAgentBase, AgentResult
from shared.models import (
    CourseOfAction,
    PlanningInitiationPackage,
    PlannerGuidance,
    AgentReasoningTrace,
    AircraftType,
)
from shared.models.simulation import (
    CrewSchedulingResult,
    CrewViolation,
)


class CrewSchedulingInput(BaseModel):
    """Input for crew scheduling agent."""
    coa: CourseOfAction
    pip: PlanningInitiationPackage


class CrewSchedulingAgent(PlanningAgentBase):
    """Agent for validating crew scheduling requirements."""
    
    agent_id = "crew_scheduling_v1"
    version = "0.1.0"
    
    # Crew rules
    MAX_DUTY_DAY_HOURS = 16.0
    MIN_CREW_REST_HOURS = 10.0
    MAX_FLIGHT_TIME_PER_LEG_HOURS = 12.0
    
    async def run(
        self,
        context: CrewSchedulingInput,
        guidance: Optional[PlannerGuidance] = None
    ) -> AgentResult[CrewSchedulingResult]:
        """Validate crew scheduling for the COA."""
        
        coa = context.coa
        pip = context.pip
        violations = []
        
        # Check 1: Crew qualification
        pip_authorized_aircraft = pip.available_assets.aircraft_types_authorized
        coa_aircraft = coa.aircraft_type
        
        if coa_aircraft not in pip_authorized_aircraft:
            violations.append(CrewViolation(
                violation_type="qualification_mismatch",
                leg_id="N/A",
                detail=f"COA aircraft {coa_aircraft} not in authorized list: {pip_authorized_aircraft}"
            ))
        
        # Check 2: Duty day and flight time limits
        crew_duty_hours = 0.0
        crew_rest_required_hours = 0.0
        
        for i, leg in enumerate(coa.legs):
            # Calculate flight hours for this leg
            flight_hours = (leg.arrival_time - leg.departure_time).total_seconds() / 3600.0
            
            # Check max flight time per leg
            if flight_hours > self.MAX_FLIGHT_TIME_PER_LEG_HOURS:
                violations.append(CrewViolation(
                    violation_type="max_flight_time_exceeded",
                    leg_id=f"leg_{i+1}",
                    detail=f"Leg {i+1} flight time {flight_hours:.1f}h exceeds max {self.MAX_FLIGHT_TIME_PER_LEG_HOURS}h"
                ))
            
            # Accumulate duty hours (show time to block-in)
            crew_duty_hours += flight_hours
            
            # If not the last leg, add crew rest required before next leg
            if i < len(coa.legs) - 1:
                next_leg = coa.legs[i + 1]
                ground_time_hours = (next_leg.departure_time - leg.arrival_time).total_seconds() / 3600.0
                
                if ground_time_hours < self.MIN_CREW_REST_HOURS:
                    violations.append(CrewViolation(
                        violation_type="crew_rest_violated",
                        leg_id=f"leg_{i+1}_to_{i+2}",
                        detail=f"Crew rest between legs {i+1} and {i+2}: {ground_time_hours:.1f}h < required {self.MIN_CREW_REST_HOURS}h"
                    ))
                    crew_rest_required_hours += self.MIN_CREW_REST_HOURS
                else:
                    crew_rest_required_hours += ground_time_hours
        
        # Check duty day limit
        if crew_duty_hours > self.MAX_DUTY_DAY_HOURS:
            violations.append(CrewViolation(
                violation_type="duty_day_exceeded",
                leg_id="overall",
                detail=f"Total duty day {crew_duty_hours:.1f}h exceeds max {self.MAX_DUTY_DAY_HOURS}h"
            ))
        
        is_feasible = len(violations) == 0
        confidence = 0.95 if is_feasible else 0.85
        
        sat_entry = self._make_sat_entry(
            agent_id=self.agent_id,
            action="crew_scheduling",
            interpretation=f"Crew duty {crew_duty_hours:.1f}h, {len(violations)} violations found.",
            constraints_binding=[],
            alternatives=[],
            selected_option_id="feasible" if is_feasible else "infeasible",
            selection_rationale=f"COA is {'feasible' if is_feasible else 'infeasible'} based on crew scheduling rules.",
            projected_outcome="Crew scheduling constraints validated." if is_feasible else "Crew scheduling violations detected.",
            confidence=confidence,
            risk_flags=["crew_overload"] if not is_feasible else [],
        )
        
        output = CrewSchedulingResult(
            coa_id=coa.id,
            is_feasible=is_feasible,
            violations=violations,
            crew_duty_hours=crew_duty_hours,
            crew_rest_required_hours=crew_rest_required_hours,
            reasoning=AgentReasoningTrace(steps=[sat_entry])
        )
        
        return AgentResult(
            output=output,
            confidence=confidence,
            reasoning_trace=AgentReasoningTrace(steps=[sat_entry])
        )
