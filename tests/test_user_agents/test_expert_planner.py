"""Tests for ExpertPlannerAgent."""

import pytest
from shared.models import (
    MissionAnalysisOutput,
    Task,
    CCIR,
    CCIRType,
    CourseOfAction,
    COAStatus,
    PlanningSession,
    SessionStatus,
    ClassificationLevel,
    AgentReasoningTrace,
)
from shared.models.simulation import RiskAssessmentResult
from test_system.user_agents.expert_planner import ExpertPlannerAgent


@pytest.mark.asyncio
async def test_expert_rejects_insufficient_ccirs():
    """Test that expert rejects analysis with < 2 CCIRs."""
    analysis = MissionAnalysisOutput(
        session_id="test",
        specified_tasks=[Task(description="Task", task_type="SPECIFIED")],
        ccirs=[CCIR(ccir_type=CCIRType.PIR, question="Test", associated_decision_point="decision")],  # Only 1 CCIR
        coa_evaluation_criteria=[]
    )
    
    agent = ExpertPlannerAgent()
    approved, message = await agent.confirm_mission_analysis(analysis)
    
    assert not approved
    assert "Insufficient CCIRs" in message


@pytest.mark.asyncio
async def test_expert_selects_lowest_risk_coa():
    """Test that expert selects COA with lowest risk score."""
    coa_a = CourseOfAction(
        id="coa-a",
        session_id="test",
        designator="COA_A",
        status=COAStatus.DRAFT,
        aircraft_type="C5",
        legs=[]
    )
    
    coa_b = CourseOfAction(
        id="coa-b",
        session_id="test",
        designator="COA_B",
        status=COAStatus.DRAFT,
        aircraft_type="C17",
        legs=[]
    )
    
    risk_results = [
        RiskAssessmentResult(
            coa_id="coa-a",
            overall_risk_score=45.0,  # Higher risk
            risk_level="MEDIUM",
            risk_factors={},
            mitigations=[],
            reasoning=AgentReasoningTrace()
        ),
        RiskAssessmentResult(
            coa_id="coa-b",
            overall_risk_score=25.0,  # Lower risk
            risk_level="LOW",
            risk_factors={},
            mitigations=[],
            reasoning=AgentReasoningTrace()
        )
    ]
    
    agent = ExpertPlannerAgent()
    selected_id, message = await agent.select_coa([coa_a, coa_b], risk_results)
    
    assert selected_id == "coa-b"  # Should select lowest risk


@pytest.mark.asyncio
async def test_expert_approves_valid_plan():
    """Test that expert approves a valid plan."""
    session = PlanningSession(
        id="test-session",
        classification=ClassificationLevel.UNCLASSIFIED,
        pip_id="pip-123",
        status=SessionStatus.INITIATION,
        created_by="test_user"
    )
    
    agent = ExpertPlannerAgent()
    approved, message = await agent.approve_plan(session)
    
    assert approved
    assert "approved" in message.lower()
