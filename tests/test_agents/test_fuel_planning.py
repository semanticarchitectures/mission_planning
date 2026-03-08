"""Tests for Fuel Planning Agent."""

import pytest
from datetime import datetime, timedelta
from shared.models import MissionLeg
from agents.fuel_planning.agent import FuelPlanningAgent, FuelPlanningInput
from agents.physics import AIRCRAFT_PERF


@pytest.fixture
def test_legs_direct():
    """Create single-leg direct route."""
    dep_time = datetime.utcnow()
    arr_time = dep_time + timedelta(hours=10)
    
    return [MissionLeg(
        leg_number=1,
        departure_icao="KDOV",
        arrival_icao="LICZ",
        departure_time=dep_time,
        arrival_time=arr_time,
        altitude_ft=37000,
        airspeed_ktas=450,
        distance_nm=4576.0,
        fuel_burn_lbs=0.0,  # Will be computed
    )]


@pytest.fixture
def test_legs_two_stop():
    """Create two-leg route with fuel stop."""
    dep_time_1 = datetime.utcnow()
    arr_time_1 = dep_time_1 + timedelta(hours=5)
    ground_time = timedelta(hours=1.5)
    dep_time_2 = arr_time_1 + ground_time
    arr_time_2 = dep_time_2 + timedelta(hours=5)
    
    return [
        MissionLeg(
            leg_number=1,
            departure_icao="KDOV",
            arrival_icao="LPLA",
            departure_time=dep_time_1,
            arrival_time=arr_time_1,
            altitude_ft=37000,
            airspeed_ktas=450,
            distance_nm=2288.0,
            fuel_burn_lbs=0.0,
        ),
        MissionLeg(
            leg_number=2,
            departure_icao="LPLA",
            arrival_icao="LICZ",
            departure_time=dep_time_2,
            arrival_time=arr_time_2,
            altitude_ft=37000,
            airspeed_ktas=450,
            distance_nm=2288.0,
            fuel_burn_lbs=0.0,
        ),
    ]


@pytest.mark.asyncio
async def test_fuel_planning_c5_direct(test_legs_direct):
    """Test fuel planning for C5 direct flight."""
    agent = FuelPlanningAgent()
    
    result = await agent.run(
        FuelPlanningInput(
            aircraft_type="C5",
            payload_lbs=80000.0,
            legs=test_legs_direct
        )
    )
    
    assert len(result.output.fuel_plan_legs) == 1
    assert result.output.total_fuel_burn_lbs > 0
    assert result.output.feasible
    assert result.output.final_fuel_margin_lbs > 0


@pytest.mark.asyncio
async def test_fuel_planning_c17_two_leg(test_legs_two_stop):
    """Test fuel planning for C17 with fuel stop."""
    agent = FuelPlanningAgent()
    
    result = await agent.run(
        FuelPlanningInput(
            aircraft_type="C17",
            payload_lbs=80000.0,
            legs=test_legs_two_stop
        )
    )
    
    assert len(result.output.fuel_plan_legs) == 2
    assert result.output.feasible
    
    # Check each leg
    for i, leg_data in enumerate(result.output.fuel_plan_legs):
        assert leg_data["fuel_on_departure_lbs"] > 0
        assert leg_data["fuel_burn_lbs"] > 0
        assert leg_data["fuel_on_arrival_lbs"] >= leg_data["reserve_lbs"]


@pytest.mark.asyncio
async def test_fuel_planning_refueling(test_legs_two_stop):
    """Test that refueling occurs at intermediate stops."""
    agent = FuelPlanningAgent()
    
    result = await agent.run(
        FuelPlanningInput(
            aircraft_type="C17",
            payload_lbs=80000.0,
            legs=test_legs_two_stop
        )
    )
    
    # Leg 1 arrival fuel should be less than leg 2 departure fuel (due to refuel)
    leg1_arrival = result.output.fuel_plan_legs[0]["fuel_on_arrival_lbs"]
    leg2_departure = result.output.fuel_plan_legs[1]["fuel_on_departure_lbs"]
    
    # After refuel, leg 2 should depart with max fuel
    perf = AIRCRAFT_PERF["C17"]
    assert abs(leg2_departure - perf["max_fuel_lbs"]) < 1.0


@pytest.mark.asyncio
async def test_fuel_planning_margin_calculation(test_legs_direct):
    """Test that fuel margin is correctly calculated."""
    agent = FuelPlanningAgent()
    
    result = await agent.run(
        FuelPlanningInput(
            aircraft_type="C5",
            payload_lbs=80000.0,
            legs=test_legs_direct
        )
    )
    
    leg_data = result.output.fuel_plan_legs[0]
    expected_margin = leg_data["fuel_on_arrival_lbs"] - leg_data["reserve_lbs"]
    assert abs(leg_data["margin_lbs"] - expected_margin) < 0.1


@pytest.mark.asyncio
async def test_fuel_planning_sat_entry(test_legs_direct):
    """Test SAT entry is populated."""
    agent = FuelPlanningAgent()
    
    result = await agent.run(
        FuelPlanningInput(
            aircraft_type="C5",
            payload_lbs=80000.0,
            legs=test_legs_direct
        )
    )
    
    assert len(result.reasoning_trace.steps) > 0
    sat = result.reasoning_trace.steps[0]
    assert sat.agent_id == agent.agent_id
    assert sat.action == "fuel_planning"
