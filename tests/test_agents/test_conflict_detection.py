"""Tests for Conflict Detection Agent."""

import pytest
from datetime import datetime, timedelta
from shared.models import (
    CourseOfAction,
    COAStatus,
    MissionLeg,
)
from agents.conflict_detection.agent import ConflictDetectionAgent, ConflictDetectionInput


@pytest.mark.asyncio
async def test_no_conflict_different_aircraft():
    """Test COA_A (C5) and COA_B (C17) same route - no conflict."""
    dep_time = datetime.utcnow() + timedelta(hours=2)
    arr_time = dep_time + timedelta(hours=8)
    
    coa_a = CourseOfAction(
        id="coa-a",
        session_id="test",
        designator="COA_A",
        status=COAStatus.DRAFT,
        aircraft_type="C5",
        legs=[
            MissionLeg(
                leg_number=1,
                departure_icao="KDOV",
                arrival_icao="LICZ",
                departure_time=dep_time,
                arrival_time=arr_time,
                altitude_ft=37000,
                airspeed_ktas=450,
                distance_nm=4066,
                fuel_burn_lbs=80000,
            )
        ]
    )
    
    coa_b = CourseOfAction(
        id="coa-b",
        session_id="test",
        designator="COA_B",
        status=COAStatus.DRAFT,
        aircraft_type="C17",  # Different aircraft
        legs=[
            MissionLeg(
                leg_number=1,
                departure_icao="KDOV",
                arrival_icao="LICZ",
                departure_time=dep_time,
                arrival_time=arr_time,
                altitude_ft=37000,
                airspeed_ktas=450,
                distance_nm=4066,
                fuel_burn_lbs=80000,
            )
        ]
    )
    
    agent = ConflictDetectionAgent()
    result = await agent.run(ConflictDetectionInput(coa=coa_a, all_coas=[coa_a, coa_b]))
    
    assert not result.output.has_conflicts
    assert len(result.output.conflicts) == 0


@pytest.mark.asyncio
async def test_same_aircraft_same_time_conflict():
    """Test same aircraft type, same departure, same time - conflict."""
    dep_time = datetime.utcnow() + timedelta(hours=2)
    arr_time = dep_time + timedelta(hours=8)
    
    coa_a = CourseOfAction(
        id="coa-a",
        session_id="test",
        designator="COA_A",
        status=COAStatus.DRAFT,
        aircraft_type="C5",
        legs=[
            MissionLeg(
                leg_number=1,
                departure_icao="KDOV",
                arrival_icao="LICZ",
                departure_time=dep_time,
                arrival_time=arr_time,
                altitude_ft=37000,
                airspeed_ktas=450,
                distance_nm=4066,
                fuel_burn_lbs=80000,
            )
        ]
    )
    
    coa_b = CourseOfAction(
        id="coa-b",
        session_id="test",
        designator="COA_B",
        status=COAStatus.DRAFT,
        aircraft_type="C5",  # Same aircraft
        legs=[
            MissionLeg(
                leg_number=1,
                departure_icao="KDOV",
                arrival_icao="EDDF",
                departure_time=dep_time,  # Same departure time
                arrival_time=arr_time,
                altitude_ft=37000,
                airspeed_ktas=450,
                distance_nm=4000,
                fuel_burn_lbs=80000,
            )
        ]
    )
    
    agent = ConflictDetectionAgent()
    result = await agent.run(ConflictDetectionInput(coa=coa_a, all_coas=[coa_a, coa_b]))
    
    assert result.output.has_conflicts
    assert len(result.output.conflicts) > 0


@pytest.mark.asyncio
async def test_no_conflict_different_times():
    """Test same aircraft type but 4h apart - no conflict."""
    dep_time_a = datetime.utcnow() + timedelta(hours=2)
    arr_time_a = dep_time_a + timedelta(hours=8)
    
    dep_time_b = dep_time_a + timedelta(hours=4)  # 4 hours apart
    arr_time_b = dep_time_b + timedelta(hours=8)
    
    coa_a = CourseOfAction(
        id="coa-a",
        session_id="test",
        designator="COA_A",
        status=COAStatus.DRAFT,
        aircraft_type="C5",
        legs=[
            MissionLeg(
                leg_number=1,
                departure_icao="KDOV",
                arrival_icao="LICZ",
                departure_time=dep_time_a,
                arrival_time=arr_time_a,
                altitude_ft=37000,
                airspeed_ktas=450,
                distance_nm=4066,
                fuel_burn_lbs=80000,
            )
        ]
    )
    
    coa_b = CourseOfAction(
        id="coa-b",
        session_id="test",
        designator="COA_B",
        status=COAStatus.DRAFT,
        aircraft_type="C5",  # Same aircraft
        legs=[
            MissionLeg(
                leg_number=1,
                departure_icao="KDOV",
                arrival_icao="EDDF",
                departure_time=dep_time_b,  # 4 hours later
                arrival_time=arr_time_b,
                altitude_ft=37000,
                airspeed_ktas=450,
                distance_nm=4000,
                fuel_burn_lbs=80000,
            )
        ]
    )
    
    agent = ConflictDetectionAgent()
    result = await agent.run(ConflictDetectionInput(coa=coa_a, all_coas=[coa_a, coa_b]))
    
    assert not result.output.has_conflicts
    assert len(result.output.conflicts) == 0
