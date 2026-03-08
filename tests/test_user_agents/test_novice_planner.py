"""Tests for NovicePlannerAgent."""

import pytest
from shared.models import (
    MissionAnalysisOutput,
    Task,
    CourseOfAction,
    COAStatus,
    PlanningSession,
    SessionStatus,
    ClassificationLevel,
)
from test_system.user_agents.novice_planner import NovicePlannerAgent


@pytest.mark.asyncio
async def test_novice_accepts_any_analysis():
    """Test that novice accepts mission analysis as-is."""
    analysis = MissionAnalysisOutput(
        session_id="test",
        specified_tasks=[],
        coa_evaluation_criteria=[]
    )
    
    agent = NovicePlannerAgent()
    approved, message = await agent.confirm_mission_analysis(analysis)
    
    assert approved
    assert "good" in message.lower()


@pytest.mark.asyncio
async def test_novice_always_selects_first_coa():
    """Test that novice always selects first COA."""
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
    
    agent = NovicePlannerAgent()
    selected_id, message = await agent.select_coa([coa_a, coa_b])
    
    assert selected_id == "coa-a"  # Should always select first


@pytest.mark.asyncio
async def test_novice_always_approves():
    """Test that novice always approves immediately."""
    session = PlanningSession(
        id="test-session",
        classification=ClassificationLevel.UNCLASSIFIED,
        pip_id="pip-123",
        status=SessionStatus.INITIATION,
        created_by="test_user"
    )
    
    agent = NovicePlannerAgent()
    approved, message = await agent.approve_plan(session)
    
    assert approved
    assert message == "Approved"
