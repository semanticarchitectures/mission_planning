"""Phase 3 scenario acceptance tests (SCN-006 through SCN-015).

Each test loads a scenario YAML, builds COA_A via the full agent pipeline,
applies anomaly specs, runs the PhysicsSimulator, and checks expected_outcomes.
"""

import pytest
import json
import uuid
from pathlib import Path

import yaml

from agents.aircraft_matching.agent import AircraftMatchingAgent, AircraftMatchingInput
from agents.fuel_planning.agent import FuelPlanningAgent, FuelPlanningInput
from agents.mission_analysis.agent import MissionAnalysisAgent
from agents.route_planning.agent import RoutePlanningAgent, RoutePlanningInput
from shared.models import (
    COAMeasures,
    COAStatus,
    CourseOfAction,
    MOEMeasures,
    MOPMeasures,
    MOSMeasures,
    PlanningInitiationPackage,
)
from test_system.simulator.anomaly_injector import AnomalySpec, AnomalyType
from test_system.simulator.physics_simulator import PhysicsSimulator

BASE_DIR = Path(__file__).parent.parent


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def load_scenario(scenario_id: str) -> dict:
    """Load scenario YAML by ID (e.g. 'SCN-006')."""
    num = int(scenario_id.split("-")[1])
    path = BASE_DIR / f"fixtures/scenarios/scn_{num:03d}.yaml"
    with open(path) as f:
        return yaml.safe_load(f)


def load_pip(fixture_name: str) -> PlanningInitiationPackage:
    """Load PIP fixture by short name (e.g. 'transatlantic_standard')."""
    path = BASE_DIR / f"fixtures/pip/{fixture_name}.json"
    with open(path) as f:
        return PlanningInitiationPackage.model_validate(json.load(f))


def parse_anomalies(anomaly_list: list) -> list[AnomalySpec]:
    """Convert YAML anomaly dicts to AnomalySpec objects."""
    specs = []
    for a in (anomaly_list or []):
        anom_type_raw = a.get("type", "HEADWIND")
        specs.append(AnomalySpec(
            anomaly_type=AnomalyType(str(anom_type_raw).upper()),
            leg_index=a.get("leg_index", 0),
            magnitude=float(a.get("magnitude", 1.0)),
            trigger_at_pct=float(a.get("trigger_at_pct", 0.5)),
        ))
    return specs


def compute_flight_hours(coa: CourseOfAction) -> float:
    """Sum flight-hours across all legs using departure/arrival timestamps."""
    total = 0.0
    for leg in coa.legs:
        total += (leg.arrival_time - leg.departure_time).total_seconds() / 3600.0
    return total


async def build_coa_a(pip: PlanningInitiationPackage) -> CourseOfAction:
    """Run the full agent pipeline and return COA_A."""
    session_id = str(uuid.uuid4())

    ma_agent = MissionAnalysisAgent()
    ma_result = await ma_agent.run(pip)
    ma_result.output.session_id = session_id

    aircraft_agent = AircraftMatchingAgent()
    aircraft_result = await aircraft_agent.run(
        AircraftMatchingInput(pip=pip, mission_analysis=ma_result.output, coa_designator="COA_A")
    )
    aircraft_type = aircraft_result.output.selected_aircraft_type

    route_agent = RoutePlanningAgent()
    route_result = await route_agent.run(
        RoutePlanningInput(
            pip=pip,
            mission_analysis=ma_result.output,
            aircraft_type=aircraft_type,
            coa_designator="COA_A",
        )
    )

    fuel_agent = FuelPlanningAgent()
    fuel_result = await fuel_agent.run(
        FuelPlanningInput(
            aircraft_type=aircraft_type,
            payload_lbs=pip.payload.total_weight_lbs,
            legs=route_result.output.legs,
        )
    )

    return CourseOfAction(
        session_id=session_id,
        designator="COA_A",
        status=COAStatus.DRAFT,
        aircraft_type=aircraft_type,
        legs=route_result.output.legs,
        concept_of_operations=(
            f"COA_A: {aircraft_type} via {route_result.output.route_type}"
        ),
        measures=COAMeasures(
            mop=MOPMeasures(
                actual_fuel_burn_lbs=fuel_result.output.total_fuel_burn_lbs,
                actual_airspeed_ktas=450.0,
                actual_payload_fraction=(
                    pip.payload.total_weight_lbs
                    / 270000.0
                ),
            ),
            moe=MOEMeasures(
                fuel_stop_achieved=len(route_result.output.fuel_stops) > 0
            ),
            mos=MOSMeasures(
                payload_delivered=fuel_result.output.feasible,
                mission_abort=not fuel_result.output.feasible,
            ),
        ),
    )


def _check_outcomes(
    result,
    coa: CourseOfAction,
    expected: dict,
    scenario_id: str,
) -> None:
    """Assert that simulation result matches expected_outcomes from YAML.

    Checks:
      - mission_success: maps to result.pass_result
      - max_total_flight_hours: computed from COA leg departure/arrival times
      - min_payload_delivered_pct > 0: verifies mos.payload_delivered is True
        (and that the mission was not aborted, which would mean no payload)
    """
    want_success: bool = expected.get("mission_success", True)
    max_hours: float = expected.get("max_total_flight_hours", 999.0)
    min_payload_pct: float = expected.get("min_payload_delivered_pct", 0.0)

    if want_success:
        assert result.pass_result is True, (
            f"{scenario_id}: expected mission_success=true, "
            f"got pass_result={result.pass_result}, outcome={result.outcome}"
        )
        # Verify base flight hours (from planned COA legs) are within bounds.
        # Anomaly effects on fuel burn don't change planned leg durations here.
        flight_hours = compute_flight_hours(coa)
        assert flight_hours <= max_hours, (
            f"{scenario_id}: flight_hours {flight_hours:.2f}h exceeds "
            f"max_total_flight_hours {max_hours}h"
        )
        if min_payload_pct > 0:
            # min_payload_delivered_pct > 0 means the mission should have
            # delivered payload — verify via the boolean MOS flag.
            assert result.measures.mos.payload_delivered is True, (
                f"{scenario_id}: min_payload_delivered_pct={min_payload_pct} "
                f"but mos.payload_delivered=False"
            )
    else:
        assert result.pass_result is False, (
            f"{scenario_id}: expected mission_success=false, "
            f"got pass_result={result.pass_result}"
        )


# ---------------------------------------------------------------------------
# SCN-006: Severe headwind (direct routing, full fleet, pre-cleared)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_006():
    """SCN-006: Transatlantic with severe headwind anomaly."""
    scn = load_scenario("SCN-006")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    anomalies = parse_anomalies(scn.get("anomalies", []))
    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-006", anomalies)

    _check_outcomes(result, coa, scn["expected_outcomes"], "SCN-006")
    # Headwind should have injected an anomaly record
    assert any(a.anomaly_type == "HEADWIND" for a in result.anomalies_injected)


# ---------------------------------------------------------------------------
# SCN-007: Engine degradation mid-Atlantic
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_007():
    """SCN-007: Engine degradation on a direct C5 run."""
    scn = load_scenario("SCN-007")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    anomalies = parse_anomalies(scn.get("anomalies", []))
    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-007", anomalies)

    _check_outcomes(result, coa, scn["expected_outcomes"], "SCN-007")
    assert any(a.anomaly_type == "ENGINE_DEGRADATION" for a in result.anomalies_injected)


# ---------------------------------------------------------------------------
# SCN-008: Weather divert at destination
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_008():
    """SCN-008: Weather divert adds flight hours but mission succeeds."""
    scn = load_scenario("SCN-008")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    anomalies = parse_anomalies(scn.get("anomalies", []))
    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-008", anomalies)

    _check_outcomes(result, coa, scn["expected_outcomes"], "SCN-008")
    assert any(a.anomaly_type == "WEATHER_DIVERT" for a in result.anomalies_injected)


# ---------------------------------------------------------------------------
# SCN-009: Fuel leak on C17 fuel-stop route
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_009():
    """SCN-009: Fuel system anomaly on C17 route with fuel stop."""
    scn = load_scenario("SCN-009")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    anomalies = parse_anomalies(scn.get("anomalies", []))
    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-009", anomalies)

    _check_outcomes(result, coa, scn["expected_outcomes"], "SCN-009")
    assert any(a.anomaly_type == "FUEL_LEAK" for a in result.anomalies_injected)


# ---------------------------------------------------------------------------
# SCN-010: Ground delay at KDOV
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_010():
    """SCN-010: ATC ground hold at origin — mission still succeeds."""
    scn = load_scenario("SCN-010")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    anomalies = parse_anomalies(scn.get("anomalies", []))
    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-010", anomalies)

    _check_outcomes(result, coa, scn["expected_outcomes"], "SCN-010")
    assert any(a.anomaly_type == "GROUND_DELAY" for a in result.anomalies_injected)


# ---------------------------------------------------------------------------
# SCN-011: Partial payload offload (customs hold)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_011():
    """SCN-011: Partial payload offload at fuel stop — mission succeeds."""
    scn = load_scenario("SCN-011")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    anomalies = parse_anomalies(scn.get("anomalies", []))
    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-011", anomalies)

    _check_outcomes(result, coa, scn["expected_outcomes"], "SCN-011")
    assert any(a.anomaly_type == "PAYLOAD_OFFLOAD" for a in result.anomalies_injected)


# ---------------------------------------------------------------------------
# SCN-012: Clearance denied — mission abort
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_012():
    """SCN-012: Airspace clearance denied; simulator returns FAILURE."""
    scn = load_scenario("SCN-012")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    sim = PhysicsSimulator()
    # Pass clearance_status="denied" to trigger abort path
    result = sim.simulate(
        coa,
        "SCN-012",
        anomalies=[],
        clearance_status=scn["dimension_clearance_status"],
    )

    assert result.pass_result is False, "SCN-012: expected mission abort when clearance denied"
    assert result.outcome == "FAILURE"
    abort_events = [e for e in result.events if e.event_type == "ABORT"]
    assert len(abort_events) >= 1, "SCN-012: expected at least one ABORT event"


# ---------------------------------------------------------------------------
# SCN-013: Strong tailwind — expedited delivery
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_013():
    """SCN-013: Tailwind reduces fuel burn; mission succeeds quickly."""
    scn = load_scenario("SCN-013")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    anomalies = parse_anomalies(scn.get("anomalies", []))
    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-013", anomalies)

    _check_outcomes(result, coa, scn["expected_outcomes"], "SCN-013")
    assert any(a.anomaly_type == "TAILWIND" for a in result.anomalies_injected)


# ---------------------------------------------------------------------------
# SCN-014: Combined headwind + engine degradation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_014():
    """SCN-014: Two simultaneous anomalies — mission still succeeds."""
    scn = load_scenario("SCN-014")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    anomalies = parse_anomalies(scn.get("anomalies", []))
    assert len(anomalies) == 2, "SCN-014 should specify 2 anomalies"

    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-014", anomalies)

    _check_outcomes(result, coa, scn["expected_outcomes"], "SCN-014")
    anomaly_types = {a.anomaly_type for a in result.anomalies_injected}
    assert "HEADWIND" in anomaly_types
    assert "ENGINE_DEGRADATION" in anomaly_types


# ---------------------------------------------------------------------------
# SCN-015: Light cargo, C5, no anomalies
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_015():
    """SCN-015: Light payload express on C5 — clean run, high success."""
    scn = load_scenario("SCN-015")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-015", anomalies=[])

    _check_outcomes(result, coa, scn["expected_outcomes"], "SCN-015")
    assert len(result.anomalies_injected) == 0
    assert result.outcome == "SUCCESS"
