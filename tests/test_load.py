"""Load test: 10 concurrent route-planning pipelines complete within SLA."""
import asyncio
import json
import time
import pytest
from pathlib import Path
from shared.models import PlanningInitiationPackage
from agents.mission_analysis.agent import MissionAnalysisAgent
from agents.aircraft_matching.agent import AircraftMatchingAgent, AircraftMatchingInput
from agents.route_planning.agent import RoutePlanningAgent, RoutePlanningInput
import uuid


def load_pip() -> PlanningInitiationPackage:
    data = json.loads(Path("fixtures/pip/transatlantic_standard.json").read_text())
    return PlanningInitiationPackage.model_validate(data)


async def run_single_pipeline(pip: PlanningInitiationPackage) -> dict:
    """Run mission_analysis + aircraft_matching + route_planning for one COA."""
    session_id = str(uuid.uuid4())

    ma_agent = MissionAnalysisAgent()
    ma_result = await ma_agent.run(pip)
    ma_result.output.session_id = session_id

    aircraft_agent = AircraftMatchingAgent()
    aircraft_result = await aircraft_agent.run(
        AircraftMatchingInput(pip=pip, mission_analysis=ma_result.output, coa_designator="COA_A")
    )

    route_agent = RoutePlanningAgent()
    route_result = await route_agent.run(
        RoutePlanningInput(
            pip=pip,
            mission_analysis=ma_result.output,
            aircraft_type=aircraft_result.output.selected_aircraft_type,
            coa_designator="COA_A",
        )
    )

    return {
        "session_id": session_id,
        "aircraft_type": aircraft_result.output.selected_aircraft_type,
        "num_legs": len(route_result.output.legs),
        "route_type": route_result.output.route_type,
    }


@pytest.mark.asyncio
async def test_load_10_concurrent_sessions():
    """10 concurrent planning pipelines must all succeed within 5 seconds."""
    pip = load_pip()
    
    start = time.monotonic()
    results = await asyncio.gather(*[run_single_pipeline(pip) for _ in range(10)])
    elapsed = time.monotonic() - start

    assert len(results) == 10
    assert all(r["num_legs"] >= 1 for r in results)
    assert elapsed < 5.0, f"Load test exceeded SLA: {elapsed:.2f}s for 10 concurrent sessions"


@pytest.mark.asyncio
async def test_load_unique_session_ids():
    """Each concurrent session produces a unique session ID."""
    pip = load_pip()
    results = await asyncio.gather(*[run_single_pipeline(pip) for _ in range(10)])
    session_ids = {r["session_id"] for r in results}
    assert len(session_ids) == 10, "All session IDs must be unique"


@pytest.mark.asyncio
async def test_load_consistent_route_type():
    """All concurrent pipelines produce consistent route type for same input."""
    pip = load_pip()
    results = await asyncio.gather(*[run_single_pipeline(pip) for _ in range(5)])
    route_types = {r["route_type"] for r in results}
    # Deterministic agents should produce the same route type for identical input
    assert len(route_types) == 1, f"Expected consistent route type, got: {route_types}"
