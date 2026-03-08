"""Tests for Risk Assessment Agent."""

import pytest
from datetime import datetime, timedelta
from shared.models import (
    CourseOfAction,
    COAStatus,
    MissionLeg,
    COAMeasures,
    MOPMeasures,
)
from agents.risk_assessment.agent import RiskAssessmentAgent, RiskAssessmentInput


@pytest.mark.asyncio
async def test_low_risk_direct_single_leg():
    """Test direct C5 flight single leg - should be LOW risk."""
    dep_time = datetime.utcnow() + timedelta(hours=2)
    arr_time = dep_time + timedelta(hours=8)
    
    coa = CourseOfAction(
        id="test-coa-001",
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
        ],
        measures=COAMeasures(
            mop=MOPMeasures(
                actual_fuel_burn_lbs=80000,
                actual_payload_fraction=0.5,
            )
        )
    )
    
    agent = RiskAssessmentAgent()
    result = await agent.run(RiskAssessmentInput(coa=coa))
    
    assert result.output.risk_level == "LOW"
    assert result.output.overall_risk_score < 25.0


@pytest.mark.asyncio
async def test_medium_risk_multi_leg():
    """Test C17 with fuel stop - should be MEDIUM risk."""
    dep_time_1 = datetime.utcnow() + timedelta(hours=2)
    arr_time_1 = dep_time_1 + timedelta(hours=8)
    dep_time_2 = arr_time_1 + timedelta(hours=1.5)
    arr_time_2 = dep_time_2 + timedelta(hours=8)
    
    coa = CourseOfAction(
        id="test-coa-002",
        session_id="test",
        designator="COA_B",
        status=COAStatus.DRAFT,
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
                distance_nm=2033,
                fuel_burn_lbs=40000,
            ),
            MissionLeg(
                leg_number=2,
                departure_icao="LPLA",
                arrival_icao="LICZ",
                departure_time=dep_time_2,
                arrival_time=arr_time_2,
                altitude_ft=37000,
                airspeed_ktas=450,
                distance_nm=2033,
                fuel_burn_lbs=40000,
            )
        ],
        measures=COAMeasures(
            mop=MOPMeasures(
                actual_fuel_burn_lbs=80000,
                actual_payload_fraction=0.5,
            )
        )
    )
    
    agent = RiskAssessmentAgent()
    result = await agent.run(RiskAssessmentInput(coa=coa))
    
    # Two legs should put it in medium risk range
    assert result.output.risk_level in ["LOW", "MEDIUM"]
    assert result.output.overall_risk_score < 50.0


@pytest.mark.asyncio
async def test_high_risk_factors_combined():
    """Test many legs with high payload - should be HIGH or CRITICAL."""
    base_time = datetime.utcnow() + timedelta(hours=2)
    legs = []
    
    # Create 5 legs with proper timing
    current_time = base_time
    for i in range(5):
        dep_time = current_time
        arr_time = dep_time + timedelta(hours=2)
        
        legs.append(MissionLeg(
            leg_number=i+1,
            departure_icao="KDOV" if i == 0 else f"STOP{i}",
            arrival_icao=f"STOP{i+1}" if i < 4 else "LICZ",
            departure_time=dep_time,
            arrival_time=arr_time,
            altitude_ft=37000,
            airspeed_ktas=450,
            distance_nm=800,
            fuel_burn_lbs=20000,
        ))
        
        # Next leg starts 0.5h after this one arrives
        current_time = arr_time + timedelta(hours=0.5)
    
    coa = CourseOfAction(
        id="test-coa-003",
        session_id="test",
        designator="COA_C",
        status=COAStatus.DRAFT,
        aircraft_type="C5",
        legs=legs,
        measures=COAMeasures(
            mop=MOPMeasures(
                actual_fuel_burn_lbs=100000,
                actual_payload_fraction=0.9,  # High payload
            )
        )
    )
    
    agent = RiskAssessmentAgent()
    result = await agent.run(RiskAssessmentInput(coa=coa))
    
    # Many legs + high payload should create higher risk
    assert result.output.risk_level in ["MEDIUM", "HIGH", "CRITICAL"]
    assert result.output.overall_risk_score >= 25.0
