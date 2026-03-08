"""Tests for Aircraft Matching Agent."""

import pytest
from datetime import datetime, timedelta
from shared.models import (
    PlanningInitiationPackage,
    CargoItem,
    PassengerManifest,
    PayloadSpec,
    AirfieldRef,
    RoutingSpec,
    TimingSpec,
    HQGuidance,
    AvailableAssets,
    AircraftType,
    ClassificationLevel,
    MissionPriority,
    ReferenceDataQuality,
    MissionAnalysisOutput,
    Task,
    EvalCriterion,
)
from agents.aircraft_matching.agent import AircraftMatchingAgent, AircraftMatchingInput


@pytest.fixture
def test_quality():
    return ReferenceDataQuality(
        timeliness=datetime.utcnow(),
        lineage="test",
        fidelity=0.95,
        validity=True,
        linkage="test",
        storage="test"
    )


def create_test_pip(test_quality, payload_lbs):
    """Create a test PIP with specified payload."""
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
                weight_lbs=payload_lbs,
                length_in=240.0,
                width_in=120.0,
                height_in=96.0,
            )],
            passengers=PassengerManifest(count=0),
            total_weight_lbs=payload_lbs,
            total_volume_cuft=1920.0,
        ),
        routing=RoutingSpec(
            origin=AirfieldRef(
                icao="KDOV",
                name="Dover",
                country_code="US",
                elevation_ft=32,
                longest_runway_ft=10000,
                quality=test_quality
            ),
            destination=AirfieldRef(
                icao="LICZ",
                name="Catania",
                country_code="IT",
                elevation_ft=18,
                longest_runway_ft=11483,
                quality=test_quality
            ),
            distance_nm=4066.0
        ),
        timing=TimingSpec(
            earliest_departure=datetime.utcnow() + timedelta(days=1),
            required_arrival=datetime.utcnow() + timedelta(days=2)
        ),
        available_assets=AvailableAssets(
            aircraft_types_authorized=[AircraftType.C5, AircraftType.C17]
        ),
        requester_unit="Test Unit",
        requester_contact="Test Contact",
        requester_authority="Test Authority"
    )


@pytest.fixture
def test_analysis():
    return MissionAnalysisOutput(
        session_id="test",
        specified_tasks=[Task(description="Test task", task_type="SPECIFIED")],
        coa_evaluation_criteria=[EvalCriterion(description="Test criterion", weight=1.0, measurement_approach="test")],
    )


@pytest.mark.asyncio
async def test_aircraft_matching_full_load(test_quality, test_analysis):
    """Test aircraft selection with 80k lb payload."""
    pip = create_test_pip(test_quality, 80000)
    agent = AircraftMatchingAgent()
    
    result = await agent.run(
        AircraftMatchingInput(
            pip=pip,
            mission_analysis=test_analysis,
            coa_designator="COA_A"
        )
    )
    
    assert result.output.selected_aircraft_type in ["C17", "C5"]
    assert result.output.score > 0
    # C5 should score better for this payload/distance
    assert result.output.selected_aircraft_type == "C5"


@pytest.mark.asyncio
async def test_aircraft_matching_light_payload(test_quality, test_analysis):
    """Test aircraft selection with 20k lb payload."""
    pip = create_test_pip(test_quality, 20000)
    agent = AircraftMatchingAgent()
    
    result = await agent.run(
        AircraftMatchingInput(
            pip=pip,
            mission_analysis=test_analysis,
            coa_designator="COA_A"
        )
    )
    
    assert result.output.selected_aircraft_type in ["C17", "C5"]
    assert result.output.score > 0


@pytest.mark.asyncio
async def test_aircraft_matching_coa_b_alternative(test_quality, test_analysis):
    """Test that COA_B gets alternative aircraft if available."""
    pip = create_test_pip(test_quality, 80000)
    agent = AircraftMatchingAgent()
    
    # Get COA_A selection
    result_a = await agent.run(
        AircraftMatchingInput(
            pip=pip,
            mission_analysis=test_analysis,
            coa_designator="COA_A"
        )
    )
    
    # Get COA_B selection
    result_b = await agent.run(
        AircraftMatchingInput(
            pip=pip,
            mission_analysis=test_analysis,
            coa_designator="COA_B"
        )
    )
    
    # COA_B should be different from COA_A
    assert result_b.output.selected_aircraft_type != result_a.output.selected_aircraft_type
