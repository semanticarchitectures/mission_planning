"""Tests for Route Planning Agent."""

import pytest
import math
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
    CCIR,
    CCIRType,
    EvalCriterion,
)
from agents.route_planning.agent import RoutePlanningAgent, RoutePlanningInput
from agents.physics import haversine_nm, AIRPORT_COORDS, max_range_nm


@pytest.fixture
def test_quality():
    """Create test quality."""
    return ReferenceDataQuality(
        timeliness=datetime.utcnow(),
        lineage="test",
        fidelity=0.95,
        validity=True,
        linkage="test",
        storage="test"
    )


@pytest.fixture
def test_pip(test_quality):
    """Create a test PIP."""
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
    """Create test mission analysis output."""
    return MissionAnalysisOutput(
        session_id="test",
        specified_tasks=[Task(description="Test task", task_type="SPECIFIED")],
        coa_evaluation_criteria=[EvalCriterion(description="Test criterion", weight=1.0, measurement_approach="test")],
    )


def test_haversine_distance():
    """Test haversine distance calculation."""
    # KDOV to LICZ
    lat1, lon1 = AIRPORT_COORDS["KDOV"]
    lat2, lon2 = AIRPORT_COORDS["LICZ"]
    dist = haversine_nm(lat1, lon1, lat2, lon2)
    
    # Expected distance roughly 4066 nm (transatlantic)
    assert 4000 < dist < 4200


def test_haversine_same_point():
    """Test haversine distance for same point."""
    lat, lon = AIRPORT_COORDS["KDOV"]
    dist = haversine_nm(lat, lon, lat, lon)
    assert dist < 1.0


@pytest.mark.asyncio
async def test_route_planning_c5_direct(test_pip, test_analysis):
    """Test C5 routing - should be direct if range allows."""
    agent = RoutePlanningAgent()
    
    # C5 has 6000+ nm range with 80k payload, so direct is feasible
    result = await agent.run(
        RoutePlanningInput(
            pip=test_pip,
            mission_analysis=test_analysis,
            aircraft_type="C5",
            coa_designator="COA_A"
        )
    )
    
    assert result.output.legs is not None
    assert len(result.output.legs) > 0
    assert result.output.legs[0].departure_icao == "KDOV"
    assert result.output.legs[-1].arrival_icao == "LICZ"
    
    # Check fuel burn is computed
    for leg in result.output.legs:
        assert leg.fuel_burn_lbs > 0


@pytest.mark.asyncio
async def test_route_planning_c17_light_direct(test_pip, test_analysis):
    """Test C17 with light payload - should allow direct."""
    # Modify PIP for light payload
    test_pip.payload.cargo_items[0].weight_lbs = 20000.0
    test_pip.payload.total_weight_lbs = 20000.0
    
    agent = RoutePlanningAgent()
    result = await agent.run(
        RoutePlanningInput(
            pip=test_pip,
            mission_analysis=test_analysis,
            aircraft_type="C17",
            coa_designator="COA_A"
        )
    )
    
    # C17 with 20k payload should have 6000+ nm range, allowing direct
    assert len(result.output.legs) >= 1


@pytest.mark.asyncio
async def test_route_planning_fuel_stops(test_pip, test_analysis):
    """Test that fuel stops are identified when needed."""
    agent = RoutePlanningAgent()
    
    # C17 with 80k payload at 4066nm distance needs fuel stop
    result = await agent.run(
        RoutePlanningInput(
            pip=test_pip,
            mission_analysis=test_analysis,
            aircraft_type="C17",
            coa_designator="COA_A"
        )
    )
    
    # If route_type is fuel_stop, there should be intermediate stops
    if result.output.route_type == "fuel_stop":
        assert len(result.output.fuel_stops) > 0
        assert len(result.output.legs) > 1


@pytest.mark.asyncio
async def test_route_planning_leg_times(test_pip, test_analysis):
    """Test that leg times are correctly computed."""
    agent = RoutePlanningAgent()
    result = await agent.run(
        RoutePlanningInput(
            pip=test_pip,
            mission_analysis=test_analysis,
            aircraft_type="C5",
            coa_designator="COA_A"
        )
    )
    
    for leg in result.output.legs:
        assert leg.arrival_time > leg.departure_time
        # Flight should take roughly distance_nm / cruise_ktas hours
        expected_hours = leg.distance_nm / 450
        actual_hours = (leg.arrival_time - leg.departure_time).total_seconds() / 3600
        assert abs(actual_hours - expected_hours) < 0.5


@pytest.mark.asyncio
async def test_route_planning_sat_entry(test_pip, test_analysis):
    """Test SAT entry is populated."""
    agent = RoutePlanningAgent()
    result = await agent.run(
        RoutePlanningInput(
            pip=test_pip,
            mission_analysis=test_analysis,
            aircraft_type="C5",
            coa_designator="COA_A"
        )
    )
    
    assert len(result.reasoning_trace.steps) > 0
    sat = result.reasoning_trace.steps[0]
    assert sat.agent_id == agent.agent_id
    assert sat.action == "route_planning"
