"""Fuel Planning Agent - computes fuel requirements and verifies feasibility."""

from typing import Optional
from pydantic import BaseModel
from agents.base import PlanningAgentBase, AgentResult
from agents.physics import fuel_burn_per_nm, AIRCRAFT_PERF
from shared.models import (
    MissionLeg,
    PlannerGuidance,
    AgentReasoningTrace,
)


class FuelPlanningInput(BaseModel):
    """Input for fuel planning agent."""
    aircraft_type: str
    payload_lbs: float
    legs: list[MissionLeg]


class FuelPlanningOutput(BaseModel):
    """Output from fuel planning agent."""
    fuel_plan_legs: list[dict]
    total_fuel_burn_lbs: float
    final_fuel_margin_lbs: float
    feasible: bool


class FuelPlanningAgent(PlanningAgentBase):
    """Agent for fuel planning: verifies feasibility and plans refueling."""
    
    agent_id = "fuel_planning_v1"
    version = "0.1.0"
    
    async def run(
        self, 
        context: FuelPlanningInput, 
        guidance: Optional[PlannerGuidance] = None
    ) -> AgentResult[FuelPlanningOutput]:
        """Compute fuel requirements for all legs and verify feasibility."""
        
        aircraft_type = context.aircraft_type
        payload_lbs = context.payload_lbs
        legs = context.legs
        perf = AIRCRAFT_PERF[aircraft_type]
        
        fuel_plan_legs = []
        warnings = []
        current_fuel = perf["max_fuel_lbs"]
        
        for leg in legs:
            gross_weight = perf["oew_lbs"] + payload_lbs + current_fuel
            burn_per_nm = fuel_burn_per_nm(aircraft_type, gross_weight)
            fuel_burn = burn_per_nm * leg.distance_nm
            fuel_after = current_fuel - fuel_burn
            
            feasible = fuel_after >= perf["reserve_fuel_lbs"]
            if not feasible:
                warnings.append(
                    f"Leg {leg.leg_number}: Insufficient fuel. Required {fuel_burn:.0f} lbs, "
                    f"available {current_fuel - perf['reserve_fuel_lbs']:.0f} lbs usable."
                )
            
            fuel_plan_legs.append({
                "leg_number": leg.leg_number,
                "fuel_on_departure_lbs": current_fuel,
                "fuel_burn_lbs": fuel_burn,
                "fuel_on_arrival_lbs": fuel_after,
                "reserve_lbs": perf["reserve_fuel_lbs"],
                "margin_lbs": fuel_after - perf["reserve_fuel_lbs"],
                "feasible": feasible,
            })
            
            # At fuel stop (not last leg), refuel to max
            if leg.leg_number < len(legs):
                current_fuel = perf["max_fuel_lbs"]
        
        total_fuel = sum(l["fuel_burn_lbs"] for l in fuel_plan_legs)
        final_margin = fuel_plan_legs[-1]["margin_lbs"] if fuel_plan_legs else 0
        overall_feasible = all(l["feasible"] for l in fuel_plan_legs)
        
        confidence = 0.90 if overall_feasible else 0.40
        
        sat_entry = self._make_sat_entry(
            agent_id=self.agent_id,
            action="fuel_planning",
            interpretation=f"Fuel plan: {len(fuel_plan_legs)} legs, total burn {total_fuel:.0f} lbs, final margin {final_margin:.0f} lbs. Feasible: {overall_feasible}",
            constraints_binding=[],
            alternatives=[],
            selected_option_id="fuel_plan",
            selection_rationale=f"Computed fuel burn for {aircraft_type} with {payload_lbs:.0f} lbs payload.",
            projected_outcome="Fuel plan complete." if overall_feasible else "Fuel plan indicates mission abort risk.",
            confidence=confidence,
            risk_flags=warnings,
        )
        
        output = FuelPlanningOutput(
            fuel_plan_legs=fuel_plan_legs,
            total_fuel_burn_lbs=total_fuel,
            final_fuel_margin_lbs=final_margin,
            feasible=overall_feasible,
        )
        
        return AgentResult(
            output=output,
            confidence=confidence,
            warnings=warnings,
            reasoning_trace=AgentReasoningTrace(steps=[sat_entry])
        )
