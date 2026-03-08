"""Tests for Crew Scheduling Agent."""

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
    CourseOfAction,
    COAStatus,
    MissionLeg,
)
from agents.crew_scheduling.agent import CrewSchedulingAgent, CrewSchedulingInput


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


@pytest.mark.asyncio
async def test_c17_feasible_short_mission(test_pip):
    """Test single-leg C17 mission under 10h with no violations."""
    # Create a short COA (single leg, under 10 hours)
    dep_time = datetime.utcnow() + timedelta(hours=2)
    arr_time = dep_time + timedelta(hours=8)
    
    coa = CourseOfAction(
        id="test-coa-001",
        session_id="test",
        designator="COA_A",
        status=COAStatus.DRAFT,
        aircraft_type=AircraftType.C17,
        legs=[
            MissionLeg(
                leg_number=1,
                departure_icao="KDOV",
                arrival_icao="LICZ",
                departure_time=dep_time,
                arrival_time=arr_time,
                altitude_ft=37000,
                airspeed_ktas=450,
                distance_nm=2000,
                fuel_burn_lbs=50000,
            )
        ]
    )
    
    agent = CrewSchedulingAgent()
    result = await agent.run(CrewSchedulingInput(coa=coa, pip=test_pip))
    
    assert result.output.is_feasible
    assert len(result.output.violations) == 0
    assert result.output.crew_duty_hours == 8.0


@pytest.mark.asyncio
async def test_crew_qualification_violation(test_pip):
    """Test C5 mission with C17-only PIP authorization."""
    # Modify PIP to authorize only C17
    test_pip.available_assets.aircraft_types_authorized = [AircraftType.C17]
    
    # Create COA with C5
    dep_time = datetime.utcnow() + timedelta(hours=2)
    arr_time = dep_time + timedelta(hours=8)
    
    coa = CourseOfAction(
        id="test-coa-002",
        session_id="test",
        designator="COA_B",
        status=COAStatus.DRAFT,
        aircraft_type=AircraftType.C5,  # Not authorized in PIP
        legs=[
            MissionLeg(
                leg_number=1,
                departure_icao="KDOV",
                arrival_icao="LICZ",
                departure_time=dep_time,
                arrival_time=arr_time,
                altitude_ft=37000,
                airspeed_ktas=450,
                distance_nm=2000,
                fuel_burn_lbs=50000,
            )
        ]
    )
    
    agent = CrewSchedulingAgent()
    result = await agent.run(CrewSchedulingInput(coa=coa, pip=test_pip))
    
    assert not result.output.is_feasible
    assert len(result.output.violations) > 0
    assert any(v.violation_type == "qualification_mismatch" for v in result.output.violations)


@pytest.mark.asyncio
async def test_duty_day_exceeded(test_pip):
    """Test 18-hour leg exceeds duty day limit."""
    dep_time = datetime.utcnow() + timedelta(hours=2)
    arr_time = dep_time + timedelta(hours=18)  # 18 hour flight
    
    coa = CourseOfAction(
        id="test-coa-003",
        session_id="test",
        designator="COA_A",
        status=COAStatus.DRAFT,
        aircraft_type=AircraftType.C5,
        legs=[
            MissionLeg(
                leg_number=1,
                departure_icao="KDOV",
                arrival_icao="LICZ",
                departure_time=dep_time,
                arrival_time=arr_time,
                altitude_ft=37000,
                airspeed_ktas=450,
                distance_nm=2000,
                fuel_burn_lbs=50000,
            )
        ]
    )
    
    agent = CrewSchedulingAgent()
    result = await agent.run(CrewSchedulingInput(coa=coa, pip=test_pip))
    
    assert not result.output.is_feasible
    assert len(result.output.violations) > 0
    assert any(v.violation_type == "duty_day_exceeded" for v in result.output.violations)


@pytest.mark.asyncio
async def test_crew_rest_compliance(test_pip):
    """Test two-leg mission with sufficient crew rest (>= 10h)."""
    dep_time_1 = datetime.utcnow() + timedelta(hours=2)
    arr_time_1 = dep_time_1 + timedelta(hours=8)
    
    # Sufficient rest: 12 hours between legs
    dep_time_2 = arr_time_1 + timedelta(hours=12)
    arr_time_2 = dep_time_2 + timedelta(hours=8)
    
    coa = CourseOfAction(
        id="test-coa-004",
        session_id="test",
        designator="COA_A",
        status=COAStatus.DRAFT,
        aircraft_type=AircraftType.C5,
        legs=[
            MissionLeg(
                leg_number=1,
                departure_icao="KDOV",
                arrival_icao="LPLA",
                departure_time=dep_time_1,
                arrival_time=arr_time_1,
                altitude_ft=37000,
                airspeed_ktas=450,
                distance_nm=2000,
                fuel_burn_lbs=50000,
            ),
            MissionLeg(
                leg_number=2,
                departure_icao="LPLA",
                arrival_icao="LICZ",
                departure_time=dep_time_2,
                arrival_time=arr_time_2,
                altitude_ft=37000,
                airspeed_ktas=450,
                distance_nm=2000,
                fuel_burn_lbs=50000,
            )
        ]
    )
    
    agent = CrewSchedulingAgent()
    result = await agent.run(CrewSchedulingInput(coa=coa, pip=test_pip))
    
    assert result.output.is_feasible
    assert len(result.output.violations) == 0
