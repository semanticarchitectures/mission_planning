"""COA Scoring Agent - evaluates and ranks COAs against mission criteria."""

from typing import Optional
from pydantic import BaseModel
from agents.base import PlanningAgentBase, AgentResult
from shared.models import (
    CourseOfAction,
    MissionAnalysisOutput,
    PlannerGuidance,
    AgentReasoningTrace,
)
from shared.models.simulation import (
    COAComparisonReport,
    ScoredCOA,
)


class COAScoringInput(BaseModel):
    """Input for COA scoring agent."""
    session_id: str
    coas: list[CourseOfAction]
    mission_analysis: MissionAnalysisOutput


class COAScoringAgent(PlanningAgentBase):
    """Agent for scoring and ranking COAs against evaluation criteria."""
    
    agent_id = "coa_scoring_v1"
    version = "0.1.0"
    
    async def run(
        self,
        context: COAScoringInput,
        guidance: Optional[PlannerGuidance] = None
    ) -> AgentResult[COAComparisonReport]:
        """Score all COAs against mission analysis criteria."""
        
        coas = context.coas
        mission_analysis = context.mission_analysis
        session_id = context.session_id
        
        scored_coas = []
        
        for coa in coas:
            criterion_scores = {}
            weighted_score = 0.0
            total_weight = 0.0
            
            # Score against each evaluation criterion
            for criterion in mission_analysis.coa_evaluation_criteria:
                criterion_name = criterion.description.lower()
                criterion_weight = criterion.weight
                
                # Determine if lower or higher is better based on criterion name
                lower_is_better = any(word in criterion_name for word in ["time", "cost", "fuel", "duration", "hours"])
                higher_is_better = any(word in criterion_name for word in ["payload", "success", "rate", "efficiency"])
                
                # Get actual value from COA measures
                actual_value = self._extract_criterion_value(coa, criterion_name)
                target_value = criterion.target_value if hasattr(criterion, 'target_value') else 100.0
                
                # Calculate score
                if actual_value is not None and target_value > 0:
                    if lower_is_better:
                        score = min(100.0, (target_value / actual_value) * 100) if actual_value > 0 else 0.0
                    else:
                        score = min(100.0, (actual_value / target_value) * 100)
                else:
                    # Rule of thumb: direct routing scores 10 points higher on time
                    num_legs = len(coa.legs) if coa.legs else 1
                    if lower_is_better:
                        score = 90.0 if num_legs == 1 else 75.0
                    else:
                        score = 85.0 if num_legs == 1 else 70.0
                
                criterion_scores[criterion_name] = score
                weighted_score += score * criterion_weight
                total_weight += criterion_weight
            
            # Calculate final weighted score
            final_score = weighted_score / total_weight if total_weight > 0 else 0.0
            
            scored_coas.append(ScoredCOA(
                coa_id=coa.id,
                final_score=final_score,
                criterion_scores=criterion_scores,
                rank=0  # Will be updated after sorting
            ))
        
        # Rank COAs by final score (highest first)
        scored_coas.sort(key=lambda x: x.final_score, reverse=True)
        for i, scored in enumerate(scored_coas, 1):
            scored.rank = i
        
        # Determine recommended COA
        recommended_coa_id = scored_coas[0].coa_id if scored_coas else None
        
        # Generate comparison narrative
        if scored_coas:
            top_score = scored_coas[0].final_score
            comparison_narrative = (
                f"COA comparison complete: {len(scored_coas)} alternatives evaluated. "
                f"Recommended: {recommended_coa_id} with score {top_score:.1f}."
            )
        else:
            comparison_narrative = "No COAs available for comparison."
        
        confidence = 0.90
        
        sat_entry = self._make_sat_entry(
            agent_id=self.agent_id,
            action="coa_scoring",
            interpretation=f"Scored {len(scored_coas)} COAs against {len(mission_analysis.coa_evaluation_criteria)} criteria.",
            constraints_binding=[],
            alternatives=[],
            selected_option_id=recommended_coa_id or "none",
            selection_rationale=f"Selected highest-scoring COA based on weighted criterion evaluation.",
            projected_outcome=comparison_narrative,
            confidence=confidence,
            risk_flags=[],
        )
        
        output = COAComparisonReport(
            session_id=session_id,
            scored_coas=scored_coas,
            recommended_coa_id=recommended_coa_id,
            comparison_narrative=comparison_narrative,
            reasoning=AgentReasoningTrace(steps=[sat_entry])
        )
        
        return AgentResult(
            output=output,
            confidence=confidence,
            reasoning_trace=AgentReasoningTrace(steps=[sat_entry])
        )
    
    def _extract_criterion_value(self, coa: CourseOfAction, criterion_name: str) -> Optional[float]:
        """Extract the value for a criterion from the COA measures."""
        criterion_lower = criterion_name.lower()
        
        # Map criterion names to measures
        if "payload" in criterion_lower:
            if coa.measures.mop.actual_payload_fraction:
                return coa.measures.mop.actual_payload_fraction * 100
            return None
        
        if "time" in criterion_lower or "duration" in criterion_lower or "hours" in criterion_lower:
            if coa.legs:
                total_hours = sum((leg.arrival_time - leg.departure_time).total_seconds() / 3600.0 for leg in coa.legs)
                return total_hours
            return None
        
        if "fuel" in criterion_lower:
            return coa.measures.mop.actual_fuel_burn_lbs
        
        if "success" in criterion_lower or "rate" in criterion_lower:
            if coa.measures.mos.payload_delivered:
                return 100.0
            return 0.0
        
        return None
