"""StandardPlanner user agent - simulates human planner."""


class StandardPlannerAgent:
    """Simulates a standard human planner for testing."""
    
    def submit_pip(self, scenario_pip: dict) -> dict:
        """Submit PIP to the system."""
        return scenario_pip
    
    def confirm_mission_analysis(self, analysis_json: dict) -> dict:
        """Accept mission analysis as-is."""
        return analysis_json
    
    def select_coa(self, coas: list[dict]) -> str:
        """Select the first COA (COA_A)."""
        if not coas:
            raise ValueError("No COAs available")
        return coas[0]["id"]
    
    def approve_coa(self, session: dict) -> dict:
        """Approve selected COA."""
        return {"decision": "APPROVE", "comments": "Approved by StandardPlannerAgent."}
