"""Tests for NL Scenarios from YAML fixtures."""

import pytest
import yaml
from pathlib import Path

from shared.models import (
    NLSessionContext,
    NLIntentType,
)
from agents.nl_interface.agent import NLInterfaceAgent, NLInput


def load_scenario(filename: str) -> dict:
    """Load a YAML scenario file."""
    path = Path("/sessions/bold-friendly-mendel/mnt/outputs/mission_planning/fixtures/nl_scenarios") / filename
    with open(path) as f:
        return yaml.safe_load(f)


@pytest.mark.asyncio
async def test_nl_scenario_001():
    """Test NL-SCN-001: Departure Time Update."""
    scenario = load_scenario("nl_scn_001.yaml")
    turns = scenario["turns"]
    
    context = NLSessionContext(session_id="scn-001")
    agent = NLInterfaceAgent()
    
    # First turn: timing update request
    nl_input = NLInput(text=turns[0]["text"], context=context)
    result = await agent.run(nl_input)
    
    assert result.output.intent.intent_type == turns[0]["expected_intent"]
    assert (result.output.pending_action is not None) == turns[0]["expect_pending"]
    context = result.output.updated_context
    
    # Second turn: confirmation
    nl_input = NLInput(text=turns[1]["text"], context=context)
    result = await agent.run(nl_input)
    
    assert result.output.intent.intent_type == turns[1]["expected_intent"]
    assert result.output.action_executed == turns[1].get("expect_action_executed", False)


@pytest.mark.asyncio
async def test_nl_scenario_002():
    """Test NL-SCN-002: COA Query."""
    scenario = load_scenario("nl_scn_002.yaml")
    turns = scenario["turns"]
    
    context = NLSessionContext(session_id="scn-002")
    agent = NLInterfaceAgent()
    
    # First turn: query
    nl_input = NLInput(text=turns[0]["text"], context=context)
    result = await agent.run(nl_input)
    
    assert result.output.intent.intent_type == turns[0]["expected_intent"]
    assert (result.output.pending_action is not None) == turns[0]["expect_pending"]
    context = result.output.updated_context
    
    # Second turn: summary
    nl_input = NLInput(text=turns[1]["text"], context=context)
    result = await agent.run(nl_input)
    
    assert result.output.intent.intent_type == turns[1]["expected_intent"]
    assert (result.output.pending_action is not None) == turns[1]["expect_pending"]


@pytest.mark.asyncio
async def test_nl_scenario_003():
    """Test NL-SCN-003: COA Selection."""
    scenario = load_scenario("nl_scn_003.yaml")
    turns = scenario["turns"]
    
    context = NLSessionContext(session_id="scn-003")
    agent = NLInterfaceAgent()
    
    # First turn: select COA
    nl_input = NLInput(text=turns[0]["text"], context=context)
    result = await agent.run(nl_input)
    
    assert result.output.intent.intent_type == turns[0]["expected_intent"]
    assert (result.output.pending_action is not None) == turns[0]["expect_pending"]
    context = result.output.updated_context
    
    # Second turn: confirm
    nl_input = NLInput(text=turns[1]["text"], context=context)
    result = await agent.run(nl_input)
    
    assert result.output.intent.intent_type == turns[1]["expected_intent"]
    assert result.output.action_executed == turns[1].get("expect_action_executed", False)


@pytest.mark.asyncio
async def test_nl_scenario_004():
    """Test NL-SCN-004: Action Cancellation."""
    scenario = load_scenario("nl_scn_004.yaml")
    turns = scenario["turns"]
    
    context = NLSessionContext(session_id="scn-004")
    agent = NLInterfaceAgent()
    
    # First turn: request change
    nl_input = NLInput(text=turns[0]["text"], context=context)
    result = await agent.run(nl_input)
    
    assert result.output.intent.intent_type == turns[0]["expected_intent"]
    assert (result.output.pending_action is not None) == turns[0]["expect_pending"]
    context = result.output.updated_context
    
    # Second turn: cancel
    nl_input = NLInput(text=turns[1]["text"], context=context)
    result = await agent.run(nl_input)
    
    assert result.output.intent.intent_type == turns[1]["expected_intent"]
    assert result.output.action_executed == turns[1].get("expect_action_executed", False)
    assert len(result.output.updated_context.pending_confirmations) == turns[1].get("expect_pending", 0)


@pytest.mark.asyncio
async def test_nl_scenario_005():
    """Test NL-SCN-005: FRAGORD Request."""
    scenario = load_scenario("nl_scn_005.yaml")
    turns = scenario["turns"]
    
    context = NLSessionContext(session_id="scn-005")
    agent = NLInterfaceAgent()
    
    # First turn: FRAGORD request
    nl_input = NLInput(text=turns[0]["text"], context=context)
    result = await agent.run(nl_input)
    
    assert result.output.intent.intent_type == turns[0]["expected_intent"]
    assert (result.output.pending_action is not None) == turns[0]["expect_pending"]
    context = result.output.updated_context
    
    # Second turn: confirm
    nl_input = NLInput(text=turns[1]["text"], context=context)
    result = await agent.run(nl_input)
    
    assert result.output.intent.intent_type == turns[1]["expected_intent"]
    assert result.output.action_executed == turns[1].get("expect_action_executed", False)
