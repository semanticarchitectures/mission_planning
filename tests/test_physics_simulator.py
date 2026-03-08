"""Tests for physics-based simulator."""

import pytest
from datetime import datetime, timedelta
from shared.models import (
    CourseOfAction,
    COAStatus,
    MissionLeg,
    COAMeasures,
    MOPMeasures,
    MOEMeasures,
    MOSMeasures,
)
from test_system.simulator.physics_simulator import PhysicsSimulator


@pytest.fixture
def test_coa_direct():
    """Create test COA with direct route."""
    dep_time = datetime.utcnow()
    arr_time = dep_time + timedelta(hours=10)
    
    return CourseOfAction(
        session_id="test-session",
        designator="COA_A",
        status=COAStatus.DRAFT,
        concept_of_operations="Test direct routing",
        aircraft_type="C5",
        legs=[MissionLeg(
            leg_number=1,
            departure_icao="KDOV",
            arrival_icao="LICZ",
            departure_time=dep_time,
            arrival_time=arr_time,
            altitude_ft=37000,
            airspeed_ktas=450,
            distance_nm=4576.0,
            fuel_burn_lbs=180000.0,
        )],
        measures=COAMeasures(
            mop=MOPMeasures(
                actual_fuel_burn_lbs=180000.0,
                actual_airspeed_ktas=450.0,
                actual_payload_fraction=0.3,
            ),
            moe=MOEMeasures(fuel_stop_achieved=False),
            mos=MOSMeasures(
                on_time_arrival=True,
                payload_delivered=True,
                mission_abort=False,
            ),
        ),
    )


@pytest.fixture
def test_coa_with_stop():
    """Create test COA with fuel stop."""
    dep_time_1 = datetime.utcnow()
    arr_time_1 = dep_time_1 + timedelta(hours=5)
    ground_time = timedelta(hours=1.5)
    dep_time_2 = arr_time_1 + ground_time
    arr_time_2 = dep_time_2 + timedelta(hours=5)
    
    return CourseOfAction(
        session_id="test-session",
        designator="COA_B",
        status=COAStatus.DRAFT,
        concept_of_operations="Test with fuel stop",
        aircraft_type="C17",
        legs=[
            MissionLeg(
                leg_number=1,
                departure_icao="KDOV",
                arrival_icao="LPLA",
                departure_time=dep_time_1,
                arrival_time=arr_time_1,
                altitude_ft=37000,
                airspeed_ktas=450,
                distance_nm=2288.0,
                fuel_burn_lbs=90000.0,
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
                fuel_burn_lbs=90000.0,
            ),
        ],
        measures=COAMeasures(
            mop=MOPMeasures(
                actual_fuel_burn_lbs=180000.0,
                actual_airspeed_ktas=450.0,
                actual_payload_fraction=0.3,
            ),
            moe=MOEMeasures(fuel_stop_achieved=True),
            mos=MOSMeasures(
                on_time_arrival=True,
                payload_delivered=True,
                mission_abort=False,
            ),
        ),
    )


def test_simulator_coa_direct(test_coa_direct):
    """Test simulator on direct COA."""
    simulator = PhysicsSimulator()
    result = simulator.simulate(test_coa_direct, "SCN-001")
    
    assert result.coa_id == test_coa_direct.id
    assert result.scenario_id == "SCN-001"
    assert result.outcome == "SUCCESS"
    assert result.pass_result is True
    assert len(result.events) > 0


def test_simulator_coa_with_stop(test_coa_with_stop):
    """Test simulator on COA with fuel stop."""
    simulator = PhysicsSimulator()
    result = simulator.simulate(test_coa_with_stop, "SCN-002")
    
    assert result.outcome == "SUCCESS"
    assert result.pass_result is True
    # Should have FUEL_STOP event
    fuel_stop_events = [e for e in result.events if e.event_type == "FUEL_STOP"]
    assert len(fuel_stop_events) > 0


def test_simulator_invalid_coa():
    """Test simulator with invalid COA (no legs)."""
    coa = CourseOfAction(
        session_id="test",
        designator="INVALID",
        status=COAStatus.DRAFT,
        aircraft_type="C5",
        legs=[],  # No legs
    )
    
    simulator = PhysicsSimulator()
    result = simulator.simulate(coa, "SCN-INVALID")
    
    assert result.outcome == "FAILURE"
    assert result.pass_result is False
    assert len(result.failures) > 0


def test_simulator_headwind_anomaly(test_coa_direct):
    """Test simulator with headwind anomaly."""
    simulator = PhysicsSimulator()
    anomalies = [
        {
            "type": "headwind",
            "leg": 1,
            "severity": "LOW",
            "description": "20kt headwind"
        }
    ]
    
    result = simulator.simulate(test_coa_direct, "SCN-003", anomalies)
    
    # Should still succeed with 5% safety margin in fuel
    assert result.outcome == "SUCCESS"


def test_simulator_events_sequence(test_coa_with_stop):
    """Test that events are in correct sequence."""
    simulator = PhysicsSimulator()
    result = simulator.simulate(test_coa_with_stop, "SCN-002")
    
    assert len(result.events) >= 4  # DEP, FUEL_STOP, FUEL_STOP, ARR minimum
    
    # Check event types
    event_types = [e.event_type for e in result.events]
    assert event_types[0] == "DEPARTURE"
    assert "FUEL_STOP" in event_types
    assert event_types[-1] in ["ARRIVAL", "ABORT"]
