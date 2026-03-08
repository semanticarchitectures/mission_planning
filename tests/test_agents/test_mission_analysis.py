"""Tests for Mission Analysis Agent."""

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
    Constraint,
    Restraint,
    ReferenceDataQuality,
    AircraftType,
    ClassificationLevel,
    MissionPriority,
)
from agents.mission_analysis.agent import MissionAnalysisAgent


@pytest.fixture
def test_pip():
    """Create a test PIP."""
    quality = ReferenceDataQuality(
        timeliness=datetime.utcnow(),
        lineage="test",
        fidelity=0.95,
        validity=True,
        linkage="test",
        storage="test"
    )
    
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
                quality=quality
            ),
            destination=AirfieldRef(
                icao="LICZ",
                name="Catania",
                country_code="IT",
                elevation_ft=18,
                longest_runway_ft=11483,
                quality=quality
            ),
            distance_nm=4576.0
        ),
        timing=TimingSpec(
            earliest_departure=datetime.utcnow() + timedelta(days=1),
            required_arrival=datetime.utcnow() + timedelta(days=2)
        ),
        constraints=[Constraint(
            description="Test constraint",
            source="test",
            hard=True,
            quality=quality
        )],
        available_assets=AvailableAssets(
            aircraft_types_authorized=[AircraftType.C5, AircraftType.C17]
        ),
        requester_unit="Test Unit",
        requester_contact="Test Contact",
        requester_authority="Test Authority"
    )


@pytest.mark.asyncio
async def test_mission_analysis_rule_based(test_pip):
    """Test rule-based mission analysis."""
    agent = MissionAnalysisAgent()
    result = await agent.run(test_pip)
    
    assert result.output.problem_statement
    assert len(result.output.ccirs) > 0
    assert len(result.output.specified_tasks) > 0
    assert len(result.output.implied_tasks) > 0
    assert len(result.output.essential_tasks) > 0
    assert len(result.output.coa_evaluation_criteria) > 0
    
    # Check weights sum to approximately 1.0
    total_weight = sum(c.weight for c in result.output.coa_evaluation_criteria)
    assert abs(total_weight - 1.0) < 0.01
    
    # Check SAT entry
    assert len(result.reasoning_trace.steps) > 0
    assert result.reasoning_trace.steps[0].confidence > 0


@pytest.mark.asyncio
async def test_mission_analysis_sat_fields(test_pip):
    """Test that SAT fields are properly populated."""
    agent = MissionAnalysisAgent()
    result = await agent.run(test_pip)
    
    sat_entry = result.reasoning_trace.steps[0]
    assert sat_entry.agent_id == agent.agent_id
    assert sat_entry.action
    assert sat_entry.interpretation
    assert sat_entry.selected_option_id
    assert sat_entry.selection_rationale
    assert sat_entry.projected_outcome
    assert 0 <= sat_entry.confidence <= 1.0


@pytest.mark.asyncio
async def test_mission_analysis_output_structure(test_pip):
    """Test output structure completeness."""
    agent = MissionAnalysisAgent()
    result = await agent.run(test_pip)
    
    # Serialize and deserialize to ensure model validity
    json_str = result.output.model_dump_json()
    from shared.models import MissionAnalysisOutput
    restored = MissionAnalysisOutput.model_validate_json(json_str)
    
    assert restored.specified_tasks == result.output.specified_tasks
    assert len(restored.coa_evaluation_criteria) == len(result.output.coa_evaluation_criteria)
