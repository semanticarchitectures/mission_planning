"""NovicePlanner user agent - simulates inexperienced planner."""

from shared.models import MissionAnalysisOutput, CourseOfAction, PlanningSession
from shared.models.simulation import RiskAssessmentResult


class NovicePlannerAgent:
    """Simulates an inexperienced planner.
    
    Behaviors:
    - Accepts mission analysis without review
    - Always selects COA_A (first in list) without examining alternatives
    - Approves plan immediately without checking constraints
    """
    
    async def confirm_mission_analysis(self, analysis: MissionAnalysisOutput) -> tuple[bool, str]:
        """Accept mission analysis as-is."""
        return (True, "Looks good to me")
    
    async def select_coa(
        self,
        coas: list[CourseOfAction],
        risk_results: list[RiskAssessmentResult] = None
    ) -> tuple[str, str]:
        """Always select first COA."""
        if not coas:
            raise ValueError("No COAs available")
        
        return (coas[0].id, "Going with the first option")
    
    async def approve_plan(self, session: PlanningSession) -> tuple[bool, str]:
        """Always approve immediately."""
        return (True, "Approved")
