"""Risk Assessment Agent - evaluates COA risk factors."""

from typing import Optional
from pydantic import BaseModel
from agents.base import PlanningAgentBase, AgentResult
from agents.physics import AIRCRAFT_PERF
from shared.models import (
    CourseOfAction,
    PlannerGuidance,
    AgentReasoningTrace,
)
from shared.models.simulation import RiskAssessmentResult


class RiskAssessmentInput(BaseModel):
    """Input for risk assessment agent."""
    coa: CourseOfAction


class RiskAssessmentAgent(PlanningAgentBase):
    """Agent for assessing mission risk based on COA characteristics."""
    
    agent_id = "risk_assessment_v1"
    version = "0.1.0"
    
    async def run(
        self,
        context: RiskAssessmentInput,
        guidance: Optional[PlannerGuidance] = None
    ) -> AgentResult[RiskAssessmentResult]:
        """Assess risk for the COA."""
        
        coa = context.coa
        risk_factors = {}
        
        # Risk Factor 1: Route complexity (number of legs)
        num_legs = len(coa.legs) if coa.legs else 0
        route_complexity_score = min(60.0, (num_legs - 1) * 15.0)
        risk_factors["route_complexity"] = route_complexity_score
        
        # Risk Factor 2: Payload density
        payload_density_score = 0.0
        if coa.aircraft_type and coa.aircraft_type in AIRCRAFT_PERF:
            actual_payload = coa.measures.mop.actual_payload_fraction or 0.5
            payload_density_score = actual_payload * 30.0
        risk_factors["payload_density"] = payload_density_score
        
        # Risk Factor 3: Fuel margin
        fuel_margin_score = 0.0
        if coa.measures.mop.actual_fuel_burn_lbs:
            if coa.aircraft_type and coa.aircraft_type in AIRCRAFT_PERF:
                max_fuel = AIRCRAFT_PERF[coa.aircraft_type]["max_fuel_lbs"]
                fuel_used = coa.measures.mop.actual_fuel_burn_lbs
                fuel_margin = 1.0 - (fuel_used / max_fuel)
                fuel_margin_score = max(0.0, 20.0 * (1.0 - fuel_margin))  # Invert: less margin = more risk
        risk_factors["fuel_margin"] = fuel_margin_score
        
        # Risk Factor 4: Schedule tightness
        total_flight_hours = 0.0
        if coa.legs:
            for leg in coa.legs:
                flight_hours = (leg.arrival_time - leg.departure_time).total_seconds() / 3600.0
                total_flight_hours += flight_hours
        
        if total_flight_hours > 10.0:
            schedule_tightness_score = 25.0
        elif total_flight_hours > 7.0:
            schedule_tightness_score = 15.0
        else:
            schedule_tightness_score = 5.0
        risk_factors["schedule_tightness"] = schedule_tightness_score
        
        # Overall risk score (weighted average)
        overall_risk_score = sum(risk_factors.values()) / len(risk_factors) if risk_factors else 0.0
        overall_risk_score = min(100.0, overall_risk_score)
        
        # Determine risk level
        if overall_risk_score < 25.0:
            risk_level = "LOW"
        elif overall_risk_score < 50.0:
            risk_level = "MEDIUM"
        elif overall_risk_score < 75.0:
            risk_level = "HIGH"
        else:
            risk_level = "CRITICAL"
        
        # Generate mitigations
        mitigations = []
        if route_complexity_score > 30:
            mitigations.append("Consider consolidating fuel stops to reduce routing complexity")
        if payload_density_score > 20:
            mitigations.append("Evaluate payload distribution and weight balance")
        if fuel_margin_score > 10:
            mitigations.append("Increase fuel reserves or reduce payload")
        if schedule_tightness_score > 20:
            mitigations.append("Plan for additional crew rest or schedule buffer")
        
        confidence = 0.90
        
        sat_entry = self._make_sat_entry(
            agent_id=self.agent_id,
            action="risk_assessment",
            interpretation=f"Risk assessment complete: {risk_level} risk with score {overall_risk_score:.1f}",
            constraints_binding=[],
            alternatives=[],
            selected_option_id=risk_level,
            selection_rationale=f"Analyzed {len(risk_factors)} risk factors to determine overall mission risk.",
            projected_outcome=f"COA carries {risk_level} mission risk.",
            confidence=confidence,
            risk_flags=[risk_level] if risk_level in ["HIGH", "CRITICAL"] else [],
        )
        
        output = RiskAssessmentResult(
            coa_id=coa.id,
            overall_risk_score=overall_risk_score,
            risk_level=risk_level,
            risk_factors=risk_factors,
            mitigations=mitigations,
            reasoning=AgentReasoningTrace(steps=[sat_entry])
        )
        
        return AgentResult(
            output=output,
            confidence=confidence,
            reasoning_trace=AgentReasoningTrace(steps=[sat_entry])
        )
