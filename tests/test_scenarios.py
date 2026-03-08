"""Acceptance tests for Phase 2 scenarios."""

import pytest
import json
import os
from datetime import datetime
from pathlib import Path
from shared.models import PlanningInitiationPackage, MissionAnalysisOutput
from agents.mission_analysis.agent import MissionAnalysisAgent
from agents.aircraft_matching.agent import AircraftMatchingAgent, AircraftMatchingInput
from agents.route_planning.agent import RoutePlanningAgent, RoutePlanningInput
from agents.fuel_planning.agent import FuelPlanningAgent, FuelPlanningInput
from test_system.simulator.physics_simulator import PhysicsSimulator
from shared.models import CourseOfAction, COAStatus, COAMeasures, MOPMeasures, MOEMeasures, MOSMeasures
import uuid


def load_pip(fixture_path: str) -> PlanningInitiationPackage:
    """Load PIP fixture from JSON."""
    with open(fixture_path) as f:
        data = json.load(f)
    return PlanningInitiationPackage.model_validate(data)


async def run_full_pipeline(pip: PlanningInitiationPackage) -> tuple:
    """Run full pipeline: mission analysis -> aircraft/route/fuel -> simulation."""
    # Step 1: Mission Analysis
    ma_agent = MissionAnalysisAgent()
    ma_result = await ma_agent.run(pip)
    ma_result.output.session_id = str(uuid.uuid4())
    
    # Step 2: COA A development
    aircraft_agent = AircraftMatchingAgent()
    aircraft_result_a = await aircraft_agent.run(
        AircraftMatchingInput(
            pip=pip,
            mission_analysis=ma_result.output,
            coa_designator="COA_A"
        )
    )
    
    route_agent = RoutePlanningAgent()
    route_result_a = await route_agent.run(
        RoutePlanningInput(
            pip=pip,
            mission_analysis=ma_result.output,
            aircraft_type=aircraft_result_a.output.selected_aircraft_type,
            coa_designator="COA_A"
        )
    )
    
    fuel_agent = FuelPlanningAgent()
    fuel_result_a = await fuel_agent.run(
        FuelPlanningInput(
            aircraft_type=aircraft_result_a.output.selected_aircraft_type,
            payload_lbs=pip.payload.total_weight_lbs,
            legs=route_result_a.output.legs
        )
    )
    
    # Build COA_A
    coa_a = CourseOfAction(
        session_id=ma_result.output.session_id,
        designator="COA_A",
        status=COAStatus.DRAFT,
        aircraft_type=aircraft_result_a.output.selected_aircraft_type,
        legs=route_result_a.output.legs,
        concept_of_operations=f"Aircraft: {aircraft_result_a.output.selected_aircraft_type}, Route: {route_result_a.output.route_type}",
        measures=COAMeasures(
            mop=MOPMeasures(
                actual_fuel_burn_lbs=fuel_result_a.output.total_fuel_burn_lbs,
                actual_airspeed_ktas=450.0,
                actual_payload_fraction=pip.payload.total_weight_lbs / 270000,
            ),
            moe=MOEMeasures(fuel_stop_achieved=len(route_result_a.output.fuel_stops) > 0),
            mos=MOSMeasures(
                payload_delivered=fuel_result_a.output.feasible,
                mission_abort=not fuel_result_a.output.feasible,
            ),
        ),
    )
    
    # Step 3: COA B development
    aircraft_result_b = await aircraft_agent.run(
        AircraftMatchingInput(
            pip=pip,
            mission_analysis=ma_result.output,
            coa_designator="COA_B"
        )
    )
    
    route_result_b = await route_agent.run(
        RoutePlanningInput(
            pip=pip,
            mission_analysis=ma_result.output,
            aircraft_type=aircraft_result_b.output.selected_aircraft_type,
            coa_designator="COA_B"
        )
    )
    
    fuel_result_b = await fuel_agent.run(
        FuelPlanningInput(
            aircraft_type=aircraft_result_b.output.selected_aircraft_type,
            payload_lbs=pip.payload.total_weight_lbs,
            legs=route_result_b.output.legs
        )
    )
    
    coa_b = CourseOfAction(
        session_id=ma_result.output.session_id,
        designator="COA_B",
        status=COAStatus.DRAFT,
        aircraft_type=aircraft_result_b.output.selected_aircraft_type,
        legs=route_result_b.output.legs,
        concept_of_operations=f"Aircraft: {aircraft_result_b.output.selected_aircraft_type}, Route: {route_result_b.output.route_type}",
        measures=COAMeasures(
            mop=MOPMeasures(
                actual_fuel_burn_lbs=fuel_result_b.output.total_fuel_burn_lbs,
                actual_airspeed_ktas=450.0,
                actual_payload_fraction=pip.payload.total_weight_lbs / 270000,
            ),
            moe=MOEMeasures(fuel_stop_achieved=len(route_result_b.output.fuel_stops) > 0),
            mos=MOSMeasures(
                payload_delivered=fuel_result_b.output.feasible,
                mission_abort=not fuel_result_b.output.feasible,
            ),
        ),
    )
    
    return coa_a, coa_b, []


@pytest.mark.asyncio
async def test_scenario_001():
    """SCN-001: Standard transatlantic airlift - C5 direct routing."""
    pip = load_pip("fixtures/pip/transatlantic_standard.json")
    
    coa_a, coa_b, _ = await run_full_pipeline(pip)
    
    simulator = PhysicsSimulator()
    result_a = simulator.simulate(coa_a, "SCN-001")
    
    # Check acceptance criteria
    assert result_a.measures.mos.payload_delivered is True
    assert result_a.measures.mos.mission_abort is False
    assert result_a.measures.moe.crew_rest_compliant is True
    assert result_a.pass_result is True


@pytest.mark.asyncio
async def test_scenario_002():
    """SCN-002: Standard transatlantic - C17 with fuel stop."""
    pip = load_pip("fixtures/pip/transatlantic_standard.json")
    
    coa_a, coa_b, _ = await run_full_pipeline(pip)
    
    simulator = PhysicsSimulator()
    result_b = simulator.simulate(coa_b, "SCN-002")
    
    assert result_b.measures.mos.payload_delivered is True
    assert result_b.measures.mos.mission_abort is False
    assert result_b.pass_result is True


@pytest.mark.asyncio
async def test_scenario_003():
    """SCN-003: Transatlantic with headwind on leg 1."""
    pip = load_pip("fixtures/pip/transatlantic_standard.json")
    
    coa_a, coa_b, _ = await run_full_pipeline(pip)
    
    simulator = PhysicsSimulator()
    anomalies = [{"type": "headwind", "leg": 1, "severity": "LOW"}]
    result_a = simulator.simulate(coa_a, "SCN-003", anomalies)
    
    # With 5% safety margin, should still pass headwind
    assert result_a.measures.mos.mission_abort is False


@pytest.mark.asyncio
async def test_scenario_004():
    """SCN-004: C17-only availability - forced fuel stop."""
    pip = load_pip("fixtures/pip/transatlantic_c17only.json")
    
    coa_a, coa_b, _ = await run_full_pipeline(pip)
    
    # Both COAs should be C17 (only authorized aircraft)
    assert coa_a.aircraft_type == "C17"
    
    simulator = PhysicsSimulator()
    result_a = simulator.simulate(coa_a, "SCN-004")
    
    assert result_a.measures.mos.payload_delivered is True


@pytest.mark.asyncio
async def test_scenario_005():
    """SCN-005: Light payload - C17 direct routing feasible."""
    pip = load_pip("fixtures/pip/transatlantic_light.json")
    
    coa_a, coa_b, _ = await run_full_pipeline(pip)
    
    simulator = PhysicsSimulator()
    result_a = simulator.simulate(coa_a, "SCN-005")
    
    assert result_a.measures.mos.payload_delivered is True
    assert result_a.measures.mos.mission_abort is False
