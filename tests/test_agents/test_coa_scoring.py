"""Tests for COA Scoring Agent."""

import pytest
from datetime import datetime, timedelta
from shared.models import (
    CourseOfAction,
    COAStatus,
    MissionLeg,
    MissionAnalysisOutput,
    Task,
    EvalCriterion,
    COAMeasures,
    MOPMeasures,
    MOSMeasures,
)
from agents.coa_scoring.agent import COAScoringAgent, COAScoringInput


@pytest.mark.asyncio
async def test_direct_route_wins_on_time():
    """Test C5 direct vs C17 fuel stop: direct wins time criterion."""
    # Direct routing COA
    dep_time_direct = datetime.utcnow() + timedelta(hours=2)
    arr_time_direct = dep_time_direct + timedelta(hours=9)
    
    coa_direct = CourseOfAction(
        id="coa-direct",
        session_id="test",
        designator="COA_A",
        status=COAStatus.DRAFT,
        aircraft_type="C5",
        legs=[
            MissionLeg(
                leg_number=1,
                departure_icao="KDOV",
                arrival_icao="LICZ",
                departure_time=dep_time_direct,
                arrival_time=arr_time_direct,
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
            ),
            mos=MOSMeasures(
                payload_delivered=True,
            )
        )
    )
    
    # Fuel stop routing COA (takes longer)
    dep_time_fs1 = datetime.utcnow() + timedelta(hours=2)
    arr_time_fs1 = dep_time_fs1 + timedelta(hours=8)
    dep_time_fs2 = arr_time_fs1 + timedelta(hours=1.5)
    arr_time_fs2 = dep_time_fs2 + timedelta(hours=8)
    
    coa_fuel_stop = CourseOfAction(
        id="coa-fuel-stop",
        session_id="test",
        designator="COA_B",
        status=COAStatus.DRAFT,
        aircraft_type="C17",
        legs=[
            MissionLeg(
                leg_number=1,
                departure_icao="KDOV",
                arrival_icao="LPLA",
                departure_time=dep_time_fs1,
                arrival_time=arr_time_fs1,
                altitude_ft=37000,
                airspeed_ktas=450,
                distance_nm=2033,
                fuel_burn_lbs=40000,
            ),
            MissionLeg(
                leg_number=2,
                departure_icao="LPLA",
                arrival_icao="LICZ",
                departure_time=dep_time_fs2,
                arrival_time=arr_time_fs2,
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
            ),
            mos=MOSMeasures(
                payload_delivered=True,
            )
        )
    )
    
    analysis = MissionAnalysisOutput(
        session_id="test",
        specified_tasks=[Task(description="Airlift", task_type="SPECIFIED")],
        coa_evaluation_criteria=[
            EvalCriterion(
                description="Mission Duration (hours)",
                weight=0.5,
                measurement_approach="lower is better"
            ),
            EvalCriterion(
                description="Payload Delivery Efficiency",
                weight=0.5,
                measurement_approach="higher is better"
            )
        ]
    )
    
    agent = COAScoringAgent()
    result = await agent.run(COAScoringInput(
        session_id="test",
        coas=[coa_direct, coa_fuel_stop],
        mission_analysis=analysis
    ))
    
    # Direct routing should win on time
    assert result.output.recommended_coa_id == "coa-direct"
    assert result.output.scored_coas[0].coa_id == "coa-direct"
    assert result.output.scored_coas[0].rank == 1


@pytest.mark.asyncio
async def test_fuel_stop_wins_on_availability():
    """Test C17 only PIP: fuel stop COA wins."""
    # Direct routing COA with C5
    dep_time = datetime.utcnow() + timedelta(hours=2)
    arr_time = dep_time + timedelta(hours=9)
    
    coa_c5 = CourseOfAction(
        id="coa-c5",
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
            ),
            mos=MOSMeasures(
                payload_delivered=False,  # Not available
            )
        )
    )
    
    # Fuel stop routing COA with C17 (available)
    dep_time_fs1 = datetime.utcnow() + timedelta(hours=2)
    arr_time_fs1 = dep_time_fs1 + timedelta(hours=8)
    dep_time_fs2 = arr_time_fs1 + timedelta(hours=1.5)
    arr_time_fs2 = dep_time_fs2 + timedelta(hours=8)
    
    coa_c17 = CourseOfAction(
        id="coa-c17",
        session_id="test",
        designator="COA_B",
        status=COAStatus.DRAFT,
        aircraft_type="C17",
        legs=[
            MissionLeg(
                leg_number=1,
                departure_icao="KDOV",
                arrival_icao="LPLA",
                departure_time=dep_time_fs1,
                arrival_time=arr_time_fs1,
                altitude_ft=37000,
                airspeed_ktas=450,
                distance_nm=2033,
                fuel_burn_lbs=40000,
            ),
            MissionLeg(
                leg_number=2,
                departure_icao="LPLA",
                arrival_icao="LICZ",
                departure_time=dep_time_fs2,
                arrival_time=arr_time_fs2,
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
            ),
            mos=MOSMeasures(
                payload_delivered=True,  # Available
            )
        )
    )
    
    analysis = MissionAnalysisOutput(
        session_id="test",
        specified_tasks=[Task(description="Airlift", task_type="SPECIFIED")],
        coa_evaluation_criteria=[
            EvalCriterion(
                description="Mission Success Rate",
                weight=1.0,
                measurement_approach="higher is better"
            )
        ]
    )
    
    agent = COAScoringAgent()
    result = await agent.run(COAScoringInput(
        session_id="test",
        coas=[coa_c5, coa_c17],
        mission_analysis=analysis
    ))
    
    # C17 fuel stop should win on availability
    assert result.output.recommended_coa_id == "coa-c17"


@pytest.mark.asyncio
async def test_recommended_coa_is_highest_score():
    """Test that recommended_coa_id matches highest scored COA."""
    coas = []
    for i in range(3):
        dep_time = datetime.utcnow() + timedelta(hours=2 + i)
        arr_time = dep_time + timedelta(hours=9)
        
        coa = CourseOfAction(
            id=f"coa-{i}",
            session_id="test",
            designator=f"COA_{chr(65+i)}",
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
                    distance_nm=4066 - i*100,  # Vary distance
                    fuel_burn_lbs=80000,
                )
            ],
            measures=COAMeasures(
                mop=MOPMeasures(
                    actual_fuel_burn_lbs=80000,
                    actual_payload_fraction=0.5,
                ),
                mos=MOSMeasures(
                    payload_delivered=True,
                )
            )
        )
        coas.append(coa)
    
    analysis = MissionAnalysisOutput(
        session_id="test",
        specified_tasks=[Task(description="Airlift", task_type="SPECIFIED")],
        coa_evaluation_criteria=[
            EvalCriterion(
                description="Distance",
                weight=1.0,
                measurement_approach="lower is better"
            )
        ]
    )
    
    agent = COAScoringAgent()
    result = await agent.run(COAScoringInput(
        session_id="test",
        coas=coas,
        mission_analysis=analysis
    ))
    
    # Verify recommended is highest score
    assert result.output.recommended_coa_id == result.output.scored_coas[0].coa_id
    # Verify rank order
    for i, scored in enumerate(result.output.scored_coas):
        assert scored.rank == i + 1
