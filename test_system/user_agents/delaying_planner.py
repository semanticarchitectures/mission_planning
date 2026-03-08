"""Delaying Planner for testing timeout and back-and-forth flow."""

from shared.models import (
    MissionAnalysisOutput,
    CourseOfAction,
)


class DelayingPlannerAgent:
    """Simulates a slow/indecisive planner who asks clarifying questions."""
    
    def __init__(self):
        self._analysis_confirmed = False
        self._coa_asked = False
        self._approval_count = 0
    
    async def confirm_mission_analysis(self, analysis: MissionAnalysisOutput) -> tuple[bool, str]:
        """First asks for clarification, then confirms."""
        if not self._analysis_confirmed:
            self._analysis_confirmed = True
            return False, "What is the basis for the CCIR classification? Please clarify."
        return True, "Understood. Mission analysis confirmed."
    
    async def select_coa(self, coas: list[CourseOfAction], *args, **kwargs) -> tuple[str, str]:
        """First asks about tradeoffs, then selects."""
        if not self._coa_asked:
            self._coa_asked = True
            coa_id = coas[0].id if coas else "COA_A"
            return coa_id, "What are the trade-offs between these COAs?"
        coa_id = coas[0].id if coas else "COA_A"
        return coa_id, "Selecting COA_A after review."
    
    async def approve_plan(self, session) -> tuple[bool, str]:
        """Requires two calls to approve."""
        self._approval_count += 1
        if self._approval_count < 2:
            return False, "Can you confirm the fuel reserves meet minimum requirements?"
        return True, "Approved after clarification."
