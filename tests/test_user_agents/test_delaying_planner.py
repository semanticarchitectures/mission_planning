"""Tests for Delaying Planner."""

import pytest
from shared.models import (
    MissionAnalysisOutput,
    CourseOfAction,
)
from test_system.user_agents.delaying_planner import DelayingPlannerAgent


@pytest.mark.asyncio
async def test_delaying_first_analysis_rejected():
    """Test first call to confirm_mission_analysis is rejected."""
    agent = DelayingPlannerAgent()
    analysis = MissionAnalysisOutput(
        session_id="test",
        specified_tasks=[],
        implied_tasks=[],
        essential_tasks=[],
        constraints=[],
        restraints=[],
        ccirs=[],
        facts=[],
        assumptions=[],
        problem_statement="Test",
        coa_evaluation_criteria=[],
        agent_reasoning=None,
    )
    
    approved, reason = await agent.confirm_mission_analysis(analysis)
    assert approved is False


@pytest.mark.asyncio
async def test_delaying_second_analysis_confirmed():
    """Test second call to confirm_mission_analysis is approved."""
    agent = DelayingPlannerAgent()
    analysis = MissionAnalysisOutput(
        session_id="test",
        specified_tasks=[],
        implied_tasks=[],
        essential_tasks=[],
        constraints=[],
        restraints=[],
        ccirs=[],
        facts=[],
        assumptions=[],
        problem_statement="Test",
        coa_evaluation_criteria=[],
        agent_reasoning=None,
    )
    
    # First call should reject
    approved1, reason1 = await agent.confirm_mission_analysis(analysis)
    assert approved1 is False
    
    # Second call should approve
    approved2, reason2 = await agent.confirm_mission_analysis(analysis)
    assert approved2 is True


@pytest.mark.asyncio
async def test_delaying_approval_requires_two_calls():
    """Test approval requires two calls."""
    agent = DelayingPlannerAgent()
    session = None
    
    # First call should reject
    approved1, reason1 = await agent.approve_plan(session)
    assert approved1 is False
    
    # Second call should approve
    approved2, reason2 = await agent.approve_plan(session)
    assert approved2 is True


@pytest.mark.asyncio
async def test_delaying_coa_selection_asks_tradeoffs():
    """Test COA selection asks about tradeoffs."""
    agent = DelayingPlannerAgent()
    coas = [CourseOfAction(session_id="test", designator="COA_A")]
    
    coa_id, reason = await agent.select_coa(coas)
    assert "trade" in reason.lower() or "trade-off" in reason.lower()
