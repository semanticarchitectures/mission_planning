"""Aircraft Matching Agent - selects best aircraft for mission."""

from typing import Optional
from pydantic import BaseModel
from agents.base import PlanningAgentBase, AgentResult
from agents.physics import max_range_nm, AIRCRAFT_PERF
from shared.models import (
    PlanningInitiationPackage,
    MissionAnalysisOutput,
    PlannerGuidance,
    AgentReasoningTrace,
)


class AircraftMatchingInput(BaseModel):
    """Input for aircraft matching agent."""
    pip: PlanningInitiationPackage
    mission_analysis: MissionAnalysisOutput
    coa_designator: str


class AircraftMatchingOutput(BaseModel):
    """Output from aircraft matching agent."""
    selected_aircraft_type: str
    score: float
    all_scores: list[dict]


class AircraftMatchingAgent(PlanningAgentBase):
    """Agent for aircraft selection: scores and selects best aircraft type."""
    
    agent_id = "aircraft_matching_v1"
    version = "0.1.0"
    
    async def run(
        self, 
        context: AircraftMatchingInput, 
        guidance: Optional[PlannerGuidance] = None
    ) -> AgentResult[AircraftMatchingOutput]:
        """Score and select best aircraft for the mission."""
        
        payload_lbs = context.pip.payload.total_weight_lbs
        distance_nm = context.pip.routing.distance_nm
        authorized = [str(a) for a in context.pip.available_assets.aircraft_types_authorized]
        
        scores = []
        for aircraft_type in ["C17", "C5"]:
            # Check if authorized
            if aircraft_type not in authorized:
                continue
            
            perf = AIRCRAFT_PERF[aircraft_type]
            
            # Check payload capacity
            if payload_lbs > perf["max_payload_lbs"]:
                scores.append({
                    "aircraft_type": aircraft_type,
                    "score": 0.0,
                    "disqualifying_factors": ["Payload exceeds max capacity"]
                })
                continue
            
            # Check range (direct or with stops)
            range_nm = max_range_nm(aircraft_type, payload_lbs)
            
            # Score: prefer aircraft that can do direct
            if range_nm >= distance_nm:
                score = 0.90  # can do direct
            elif range_nm >= distance_nm / 2:
                score = 0.75  # needs 1 stop
            else:
                score = 0.50  # needs multiple stops
            
            # Fuel efficiency bonus
            if aircraft_type == "C17" and guidance and guidance.prioritize_fuel_efficiency:
                score += 0.05
            
            scores.append({
                "aircraft_type": aircraft_type,
                "score": score,
                "disqualifying_factors": [],
                "range_nm": range_nm
            })
        
        # Find best option
        if not scores or all(s["score"] == 0 for s in scores):
            best = {"aircraft_type": "C17", "score": 0.5, "disqualifying_factors": []}
        else:
            best = max([s for s in scores if s["score"] > 0], key=lambda x: x["score"])
        
        # For COA_B, prefer alternative aircraft if available
        if context.coa_designator == "COA_B":
            alternatives = [s for s in scores if s["aircraft_type"] != best["aircraft_type"] and s["score"] > 0]
            if alternatives:
                best = alternatives[0]
        
        sat_entry = self._make_sat_entry(
            agent_id=self.agent_id,
            action="aircraft_matching",
            interpretation=f"Evaluated {len(scores)} aircraft types. Selected {best['aircraft_type']} with score {best['score']:.2f}.",
            constraints_binding=[c.id for c in context.pip.constraints],
            alternatives=[
                {
                    "option_id": s["aircraft_type"],
                    "description": f"{s['aircraft_type']}: range={s.get('range_nm', 0):.0f}nm, payload_feasible={s['score'] > 0}",
                    "score": s["score"],
                    "disqualifying_factors": s.get("disqualifying_factors", [])
                }
                for s in scores
            ],
            selected_option_id=best["aircraft_type"],
            selection_rationale=f"Selected {best['aircraft_type']} for {context.coa_designator} based on range and payload capacity.",
            projected_outcome=f"{best['aircraft_type']} selected and ready for route planning.",
            confidence=best["score"],
            risk_flags=[],
        )
        
        output = AircraftMatchingOutput(
            selected_aircraft_type=best["aircraft_type"],
            score=best["score"],
            all_scores=scores,
        )
        
        return AgentResult(
            output=output,
            confidence=best["score"],
            reasoning_trace=AgentReasoningTrace(steps=[sat_entry])
        )
