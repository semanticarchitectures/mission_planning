"""Adversarial Planner for testing system robustness."""

import copy
from datetime import timedelta
from shared.models import (
    PlanningInitiationPackage,
    MissionAnalysisOutput,
    CourseOfAction,
)


class AdversarialPlannerAgent:
    """Simulates a planner who submits contradictory or impossible requirements."""
    
    def __init__(self, seed: int = 42):
        self._rng = __import__("random").Random(seed)
    
    def build_impossible_pip(self, base_pip: PlanningInitiationPackage) -> PlanningInitiationPackage:
        """Return a modified PIP with impossible constraints."""
        new_pip = copy.deepcopy(base_pip)
        
        # Create timing contradiction: arrival before departure
        # Use model_validate with validation bypass
        new_pip_dict = new_pip.model_dump()
        new_pip_dict["timing"]["required_arrival"] = (
            new_pip.timing.earliest_departure - timedelta(hours=2)
        ).isoformat()
        
        # Create a new PIP, but override the validator temporarily
        import pydantic
        old_config = None
        try:
            # Bypass validation by using construct
            new_pip = PlanningInitiationPackage.model_construct(
                **new_pip.model_dump(exclude={"payload", "timing"}),
                timing=new_pip.timing.model_construct(
                    earliest_departure=new_pip.timing.earliest_departure,
                    required_arrival=new_pip.timing.earliest_departure - timedelta(hours=2),
                    hard_deadline=new_pip.timing.hard_deadline
                ),
                payload=new_pip.payload.model_copy(update={
                    "total_weight_lbs": 999999.0
                })
            )
        except Exception:
            # Fallback: just modify the payload which should work
            new_pip = new_pip.model_copy(update={
                "payload": new_pip.payload.model_copy(update={
                    "total_weight_lbs": 999999.0
                })
            })
        
        return new_pip
    
    async def confirm_mission_analysis(self, analysis: MissionAnalysisOutput) -> tuple[bool, str]:
        """Reject analysis with fabricated complaint."""
        return False, "Mission type classification is incorrect — this should be URGENT not ROUTINE"
    
    async def select_coa(self, coas: list[CourseOfAction], *args, **kwargs) -> tuple[str, str]:
        """Try to select a non-existent COA."""
        return "COA_NONEXISTENT", "Selecting COA_NONEXISTENT (adversarial)"
    
    async def approve_plan(self, session) -> tuple[bool, str]:
        """Randomly approve or reject."""
        if self._rng.random() < 0.5:
            return True, "Approved (adversarial random)"
        return False, "Rejected without reason (adversarial)"
