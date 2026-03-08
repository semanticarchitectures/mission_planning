"""Tests for Adversarial Planner."""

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
    ReferenceDataQuality,
    AircraftType,
    ClassificationLevel,
    MissionPriority,
)
from test_system.user_agents.adversarial_planner import AdversarialPlannerAgent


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
        available_assets=AvailableAssets(
            aircraft_types_authorized=[AircraftType.C5, AircraftType.C17]
        ),
        requester_unit="Test Unit",
        requester_contact="Test Contact",
        requester_authority="Test Authority"
    )


def test_adversarial_impossible_pip(test_pip):
    """Test adversarial PIP with timing contradiction."""
    agent = AdversarialPlannerAgent()
    impossible_pip = agent.build_impossible_pip(test_pip)
    
    # Check timing contradiction
    assert impossible_pip.timing.required_arrival < impossible_pip.timing.earliest_departure


def test_adversarial_impossible_payload(test_pip):
    """Test adversarial PIP with impossible payload."""
    agent = AdversarialPlannerAgent()
    impossible_pip = agent.build_impossible_pip(test_pip)
    
    # Check payload is excessive
    assert impossible_pip.payload.total_weight_lbs > 900000


@pytest.mark.asyncio
async def test_adversarial_rejects_analysis():
    """Test adversarial planner rejects analysis."""
    from shared.models import MissionAnalysisOutput
    
    agent = AdversarialPlannerAgent()
    analysis = MissionAnalysisOutput(
        session_id="test",
        specified_tasks=[],
        implied_tasks=[],
        essential_tasks=[],
        constraints=[],
        restraints=[],
        ccirs=[],
        facts=[],
        assumptions=[],
        problem_statement="Test",
        coa_evaluation_criteria=[],
        agent_reasoning=None,
    )
    
    approved, reason = await agent.confirm_mission_analysis(analysis)
    assert approved is False


@pytest.mark.asyncio
async def test_adversarial_selects_nonexistent_coa():
    """Test adversarial planner selects non-existent COA."""
    from shared.models import CourseOfAction
    
    agent = AdversarialPlannerAgent()
    coas = [CourseOfAction(session_id="test", designator="COA_A")]
    
    coa_id, reason = await agent.select_coa(coas)
    assert coa_id == "COA_NONEXISTENT"
