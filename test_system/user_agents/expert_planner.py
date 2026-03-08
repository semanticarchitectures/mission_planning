"""ExpertPlanner user agent - simulates experienced AMC planner."""

from datetime import datetime
from shared.models import MissionAnalysisOutput, CourseOfAction, PlanningSession
from shared.models.simulation import RiskAssessmentResult


class ExpertPlannerAgent:
    """Simulates an experienced AMC mission planner.
    
    Behaviors:
    - Reviews mission analysis carefully; challenges if CCIR count < 2
    - Reviews all COAs; selects the one with lowest risk_score
    - Challenges COAs where crew_duty_hours > 14
    - Always adds a note when approving
    """
    
    async def confirm_mission_analysis(self, analysis: MissionAnalysisOutput) -> tuple[bool, str]:
        """Review mission analysis and confirm or challenge."""
        ccirs = analysis.ccirs if hasattr(analysis, 'ccirs') else []
        
        if len(ccirs) < 2:
            return (False, "Insufficient CCIRs - need at least 2 for comprehensive analysis")
        
        return (True, "Mission analysis confirmed - all criteria met")
    
    async def select_coa(
        self,
        coas: list[CourseOfAction],
        risk_results: list[RiskAssessmentResult] = None
    ) -> tuple[str, str]:
        """Select COA with lowest risk score."""
        if not coas:
            raise ValueError("No COAs available")
        
        if not risk_results:
            # Fallback: select first COA
            return (coas[0].id, f"Selected {coas[0].designator}: default selection")
        
        # Find COA with lowest risk score
        best_coa = None
        best_score = float('inf')
        
        for risk_result in risk_results:
            if risk_result.overall_risk_score < best_score:
                best_score = risk_result.overall_risk_score
                best_coa = risk_result.coa_id
        
        # Find the corresponding COA object
        for coa in coas:
            if coa.id == best_coa:
                return (coa.id, f"Selected {coa.designator}: lowest risk score {best_score:.1f}")
        
        # Fallback
        return (coas[0].id, "Selected first COA")
    
    async def approve_plan(self, session: PlanningSession) -> tuple[bool, str]:
        """Approve or challenge the selected plan."""
        # Check crew scheduling results
        if hasattr(session, 'crew_scheduling_results'):
            for result in session.crew_scheduling_results:
                if hasattr(result, 'crew_duty_hours') and result.crew_duty_hours > 14:
                    return (False, "COA has unacceptable crew duty hours (> 14)")
        
        return (True, f"Plan approved by ExpertPlanner at {datetime.utcnow().isoformat()}Z")
