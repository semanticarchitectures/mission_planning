"""Tests for Natural Language Interface Agent."""

import pytest
from datetime import datetime, timedelta

from shared.models import (
    NLSessionContext,
    NLIntentType,
    PlanningInitiationPackage,
    CargoItem,
    PassengerManifest,
    PayloadSpec,
    AirfieldRef,
    RoutingSpec,
    TimingSpec,
    HQGuidance,
    AvailableAssets,
    Constraint,
    Restraint,
    ReferenceDataQuality,
    AircraftType,
    ClassificationLevel,
    MissionPriority,
)
from agents.nl_interface.agent import NLInterfaceAgent, NLInput


@pytest.fixture
def test_pip():
    """Create a test PIP."""
    quality = ReferenceDataQuality(
        timeliness=datetime.utcnow(),
        lineage="test",
        fidelity=0.95,
        validity=True,
        linkage="test",
        storage="test"
    )
    
    return PlanningInitiationPackage(
        classification=ClassificationLevel.UNCLASSIFIED,
        priority=MissionPriority.ROUTINE,
        hq_guidance=HQGuidance(
            operational_approach="standard",
            commanders_initial_guidance="Test mission"
        ),
        payload=PayloadSpec(
            cargo_items=[CargoItem(
                item_id="test-001",
                description="Test cargo",
                weight_lbs=80000.0,
                length_in=240.0,
                width_in=120.0,
                height_in=96.0,
            )],
            passengers=PassengerManifest(count=0),
            total_weight_lbs=80000.0,
            total_volume_cuft=1920.0,
        ),
        routing=RoutingSpec(
            origin=AirfieldRef(
                icao="KDOV",
                name="Dover",
                country_code="US",
                elevation_ft=32,
                longest_runway_ft=10000,
                quality=quality
            ),
            destination=AirfieldRef(
                icao="LICZ",
                name="Catania",
                country_code="IT",
                elevation_ft=18,
                longest_runway_ft=11483,
                quality=quality
            ),
            distance_nm=4576.0
        ),
        timing=TimingSpec(
            earliest_departure=datetime.utcnow() + timedelta(days=1),
            required_arrival=datetime.utcnow() + timedelta(days=2)
        ),
        constraints=[Constraint(
            description="Test constraint",
            source="test",
            hard=True,
            quality=quality
        )],
        available_assets=AvailableAssets(
            aircraft_types_authorized=[AircraftType.C5, AircraftType.C17]
        ),
        requester_unit="Test Unit",
        requester_contact="Test Contact",
        requester_authority="Test Authority"
    )


@pytest.mark.asyncio
async def test_nl_parse_timing_update():
    """Test parsing timing update intent."""
    context = NLSessionContext(session_id="test-session")
    nl_input = NLInput(
        text="Update departure to 0600Z",
        context=context,
    )
    
    agent = NLInterfaceAgent()
    result = await agent.run(nl_input)
    
    assert result.output.intent.intent_type == NLIntentType.UPDATE_TIMING
    assert result.output.pending_action is not None
    assert result.output.pending_action.action_type == "update_timing"


@pytest.mark.asyncio
async def test_nl_parse_query_coa():
    """Test parsing COA query intent."""
    context = NLSessionContext(session_id="test-session")
    nl_input = NLInput(
        text="Why was Lajes selected?",
        context=context,
    )
    
    agent = NLInterfaceAgent()
    result = await agent.run(nl_input)
    
    assert result.output.intent.intent_type == NLIntentType.QUERY_COA
    assert result.output.pending_action is None


@pytest.mark.asyncio
async def test_nl_confirm_action():
    """Test confirming a pending action."""
    context = NLSessionContext(session_id="test-session")
    from shared.models import PendingAction
    context.pending_confirmations.append(PendingAction(
        action_type="update_timing",
        description="Update departure to 0600Z",
        payload={"field": "earliest_departure", "value": "0600Z"}
    ))
    
    nl_input = NLInput(
        text="yes",
        context=context,
    )
    
    agent = NLInterfaceAgent()
    result = await agent.run(nl_input)
    
    assert result.output.intent.intent_type == NLIntentType.CONFIRM_ACTION
    assert result.output.action_executed is True
    assert len(result.output.updated_context.pending_confirmations) == 0


@pytest.mark.asyncio
async def test_nl_reject_action():
    """Test rejecting a pending action."""
    context = NLSessionContext(session_id="test-session")
    from shared.models import PendingAction
    context.pending_confirmations.append(PendingAction(
        action_type="update_timing",
        description="Update departure to 0600Z",
        payload={"field": "earliest_departure", "value": "0600Z"}
    ))
    
    nl_input = NLInput(
        text="cancel",
        context=context,
    )
    
    agent = NLInterfaceAgent()
    result = await agent.run(nl_input)
    
    assert result.output.intent.intent_type == NLIntentType.REJECT_ACTION
    assert len(result.output.updated_context.pending_confirmations) == 0


@pytest.mark.asyncio
async def test_nl_request_summary(test_pip):
    """Test requesting a summary."""
    context = NLSessionContext(session_id="test-session")
    nl_input = NLInput(
        text="What is the plan status?",
        context=context,
        pip=test_pip,
    )
    
    agent = NLInterfaceAgent()
    result = await agent.run(nl_input)
    
    assert result.output.intent.intent_type == NLIntentType.REQUEST_SUMMARY
    assert len(result.output.response_text) > 0
    assert "MISSION PLAN SUMMARY" in result.output.response_text


@pytest.mark.asyncio
async def test_nl_unknown_input():
    """Test unknown input handling."""
    context = NLSessionContext(session_id="test-session")
    nl_input = NLInput(
        text="xyzzy",
        context=context,
    )
    
    agent = NLInterfaceAgent()
    result = await agent.run(nl_input)
    
    assert result.output.intent.intent_type == NLIntentType.UNKNOWN
    assert "didn't understand" in result.output.response_text
