"""Phase 5 scenario acceptance tests (SCN-016 through SCN-030).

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
# Helpers (copied from test_scenarios_phase3.py)
# ---------------------------------------------------------------------------

def load_scenario(scenario_id: str) -> dict:
    """Load scenario YAML by ID (e.g. 'SCN-016')."""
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
    """Assert that simulation result matches expected_outcomes from YAML."""
    want_success: bool = expected.get("mission_success", True)
    max_hours: float = expected.get("max_total_flight_hours", 999.0)
    min_payload_pct: float = expected.get("min_payload_delivered_pct", 0.0)

    if want_success:
        assert result.pass_result is True, (
            f"{scenario_id}: expected mission_success=true, "
            f"got pass_result={result.pass_result}, outcome={result.outcome}"
        )
        flight_hours = compute_flight_hours(coa)
        assert flight_hours <= max_hours, (
            f"{scenario_id}: flight_hours {flight_hours:.2f}h exceeds "
            f"max_total_flight_hours {max_hours}h"
        )
        if min_payload_pct > 0:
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
# SCN-016: C17 Fuel Stop with Tailwind Assist
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_016():
    """SCN-016: C17 fuel stop with favorable tailwind."""
    scn = load_scenario("SCN-016")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    anomalies = parse_anomalies(scn.get("anomalies", []))
    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-016", anomalies)

    _check_outcomes(result, coa, scn["expected_outcomes"], "SCN-016")
    assert any(a.anomaly_type == "TAILWIND" for a in result.anomalies_injected)


# ---------------------------------------------------------------------------
# SCN-017: Adverse Weather with Partial Clearance
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_017():
    """SCN-017: Adverse weather with partial clearance (delays, not denial)."""
    scn = load_scenario("SCN-017")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    anomalies = parse_anomalies(scn.get("anomalies", []))
    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-017", anomalies, clearance_status=scn.get("dimension_clearance_status"))

    _check_outcomes(result, coa, scn["expected_outcomes"], "SCN-017")


# ---------------------------------------------------------------------------
# SCN-018: C17 Fuel Stop with Headwind and Fuel Leak
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_018():
    """SCN-018: Fuel stop with headwind and fuel leak anomalies."""
    scn = load_scenario("SCN-018")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    anomalies = parse_anomalies(scn.get("anomalies", []))
    assert len(anomalies) == 2, "SCN-018 should specify 2 anomalies"

    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-018", anomalies)

    _check_outcomes(result, coa, scn["expected_outcomes"], "SCN-018")
    anomaly_types = {a.anomaly_type for a in result.anomalies_injected}
    assert "HEADWIND" in anomaly_types
    assert "FUEL_LEAK" in anomaly_types


# ---------------------------------------------------------------------------
# SCN-019: C5 Direct with Partial Clearance Delay
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_019():
    """SCN-019: C5 direct with partial clearance delays."""
    scn = load_scenario("SCN-019")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    anomalies = parse_anomalies(scn.get("anomalies", []))
    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-019", anomalies, clearance_status=scn.get("dimension_clearance_status"))

    _check_outcomes(result, coa, scn["expected_outcomes"], "SCN-019")


# ---------------------------------------------------------------------------
# SCN-020: Maximum Payload Stress Test - C5
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_020():
    """SCN-020: C5 direct with maximum payload — clean run."""
    scn = load_scenario("SCN-020")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-020", anomalies=[])

    _check_outcomes(result, coa, scn["expected_outcomes"], "SCN-020")
    assert result.outcome == "SUCCESS"


# ---------------------------------------------------------------------------
# SCN-021: Fuel Stop Route - Clearance Denied at Departure
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_021():
    """SCN-021: Fuel stop with clearance denied — mission abort."""
    scn = load_scenario("SCN-021")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-021", anomalies=[], clearance_status=scn.get("dimension_clearance_status"))

    assert result.pass_result is False, "SCN-021: expected mission abort when clearance denied"
    assert result.outcome == "FAILURE"
    abort_events = [e for e in result.events if e.event_type == "ABORT"]
    assert len(abort_events) >= 1, "SCN-021: expected at least one ABORT event"


# ---------------------------------------------------------------------------
# SCN-022: C5 Direct Express with Strong Tailwind
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_022():
    """SCN-022: C5 direct with strong tailwind — expedited."""
    scn = load_scenario("SCN-022")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    anomalies = parse_anomalies(scn.get("anomalies", []))
    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-022", anomalies)

    _check_outcomes(result, coa, scn["expected_outcomes"], "SCN-022")
    assert any(a.anomaly_type == "TAILWIND" for a in result.anomalies_injected)


# ---------------------------------------------------------------------------
# SCN-023: C17 Fuel Stop - Headwind with Degraded Aircraft
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_023():
    """SCN-023: Fuel stop with headwind and degraded aircraft."""
    scn = load_scenario("SCN-023")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    anomalies = parse_anomalies(scn.get("anomalies", []))
    assert len(anomalies) == 2, "SCN-023 should specify 2 anomalies"

    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-023", anomalies)

    _check_outcomes(result, coa, scn["expected_outcomes"], "SCN-023")
    anomaly_types = {a.anomaly_type for a in result.anomalies_injected}
    assert "HEADWIND" in anomaly_types
    assert "ENGINE_DEGRADATION" in anomaly_types


# ---------------------------------------------------------------------------
# SCN-024: Degraded Asset with Partial Clearance
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_024():
    """SCN-024: Degraded asset with partial clearance."""
    scn = load_scenario("SCN-024")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    anomalies = parse_anomalies(scn.get("anomalies", []))
    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-024", anomalies, clearance_status=scn.get("dimension_clearance_status"))

    _check_outcomes(result, coa, scn["expected_outcomes"], "SCN-024")


# ---------------------------------------------------------------------------
# SCN-025: C17 Direct - Adverse Weather Divert
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_025():
    """SCN-025: C17 direct with adverse weather divert (fuel stop will be used)."""
    scn = load_scenario("SCN-025")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    anomalies = parse_anomalies(scn.get("anomalies", []))
    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-025", anomalies)

    _check_outcomes(result, coa, scn["expected_outcomes"], "SCN-025")


# ---------------------------------------------------------------------------
# SCN-026: Fuel Stop with Degraded Asset and Partial Clearance
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_026():
    """SCN-026: Fuel stop with degraded asset and partial clearance."""
    scn = load_scenario("SCN-026")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    anomalies = parse_anomalies(scn.get("anomalies", []))
    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-026", anomalies, clearance_status=scn.get("dimension_clearance_status"))

    _check_outcomes(result, coa, scn["expected_outcomes"], "SCN-026")


# ---------------------------------------------------------------------------
# SCN-027: Light Cargo Express - Maximum Tailwind
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_027():
    """SCN-027: Light cargo direct with maximum tailwind."""
    scn = load_scenario("SCN-027")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    anomalies = parse_anomalies(scn.get("anomalies", []))
    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-027", anomalies)

    _check_outcomes(result, coa, scn["expected_outcomes"], "SCN-027")
    assert any(a.anomaly_type == "TAILWIND" for a in result.anomalies_injected)


# ---------------------------------------------------------------------------
# SCN-028: Worst Case - Headwind Plus Ground Delay on Fuel Stop Route
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_028():
    """SCN-028: Fuel stop with severe headwind and long ground delay."""
    scn = load_scenario("SCN-028")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    anomalies = parse_anomalies(scn.get("anomalies", []))
    assert len(anomalies) == 2, "SCN-028 should specify 2 anomalies"

    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-028", anomalies)

    _check_outcomes(result, coa, scn["expected_outcomes"], "SCN-028")
    anomaly_types = {a.anomaly_type for a in result.anomalies_injected}
    assert "HEADWIND" in anomaly_types
    assert "GROUND_DELAY" in anomaly_types


# ---------------------------------------------------------------------------
# SCN-029: C5 Clearance Denied
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_029():
    """SCN-029: C5 direct with clearance denied — mission abort."""
    scn = load_scenario("SCN-029")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-029", anomalies=[], clearance_status=scn.get("dimension_clearance_status"))

    assert result.pass_result is False, "SCN-029: expected mission abort when clearance denied"
    assert result.outcome == "FAILURE"
    abort_events = [e for e in result.events if e.event_type == "ABORT"]
    assert len(abort_events) >= 1, "SCN-029: expected at least one ABORT event"


# ---------------------------------------------------------------------------
# SCN-030: Maximum Stress - Weather Divert and Engine Degradation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_030():
    """SCN-030: Fuel stop with weather divert and engine degradation."""
    scn = load_scenario("SCN-030")
    pip = load_pip(scn["pip_fixture"])
    coa = await build_coa_a(pip)

    anomalies = parse_anomalies(scn.get("anomalies", []))
    assert len(anomalies) == 2, "SCN-030 should specify 2 anomalies"

    sim = PhysicsSimulator()
    result = sim.simulate(coa, "SCN-030", anomalies)

    _check_outcomes(result, coa, scn["expected_outcomes"], "SCN-030")
    anomaly_types = {a.anomaly_type for a in result.anomalies_injected}
    assert "WEATHER_DIVERT" in anomaly_types
    assert "ENGINE_DEGRADATION" in anomaly_types
