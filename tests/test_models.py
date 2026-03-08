"""Test Pydantic models."""

import pytest
from datetime import datetime, timedelta
from pydantic import ValidationError

from shared.models import (
    PlanningInitiationPackage,
    TimingSpec,
    PayloadSpec,
    Constraint,
    Restraint,
    SATEntry,
    MissionLeg,
    AirfieldRef,
    ReferenceDataQuality,
    PlanningSession,
    CourseOfAction,
    SimulationResult,
    COAMeasures,
    PassengerManifest,
    CargoItem,
    AvailableAssets,
    AircraftType,
    ClassificationLevel,
    MissionPriority,
)


@pytest.mark.asyncio
async def test_planning_initiation_package_happy_path(pip_fixture):
    """Test happy path construction of PlanningInitiationPackage."""
    assert pip_fixture.id is not None
    assert pip_fixture.classification == ClassificationLevel.UNCLASSIFIED
    assert pip_fixture.priority == MissionPriority.ROUTINE
    assert pip_fixture.routing.distance_nm == 4576.0
    assert len(pip_fixture.constraints) == 1
    assert len(pip_fixture.restraints) == 1


@pytest.mark.asyncio
async def test_timing_spec_validation_fails():
    """Test that required_arrival before earliest_departure raises ValidationError."""
    now = datetime.utcnow()
    with pytest.raises(ValidationError) as exc_info:
        TimingSpec(
            earliest_departure=now,
            required_arrival=now - timedelta(hours=1),
        )
    assert "required_arrival must be after earliest_departure" in str(exc_info.value)


@pytest.mark.asyncio
async def test_payload_spec_weight_validation():
    """Test that PayloadSpec validates total_weight_lbs."""
    quality = ReferenceDataQuality(
        timeliness=datetime.utcnow(),
        lineage="test",
        fidelity=0.9,
        validity=True,
        linkage="test",
        storage="test",
    )

    # Incorrect total weight should fail
    with pytest.raises(ValidationError) as exc_info:
        PayloadSpec(
            cargo_items=[
                CargoItem(
                    item_id="item1",
                    description="test",
                    weight_lbs=100.0,
                    length_in=10.0,
                    width_in=10.0,
                    height_in=10.0,
                )
            ],
            passengers=PassengerManifest(count=0),
            total_weight_lbs=200.0,  # Wrong: should be 100
            total_volume_cuft=1000.0,
        )
    assert "total_weight_lbs" in str(exc_info.value)


@pytest.mark.asyncio
async def test_constraint_empty_source_validation():
    """Test that Constraint with empty source raises ValidationError."""
    quality = ReferenceDataQuality(
        timeliness=datetime.utcnow(),
        lineage="test",
        fidelity=0.9,
        validity=True,
        linkage="test",
        storage="test",
    )

    with pytest.raises(ValidationError):
        Constraint(
            description="test",
            source="",  # Empty source should fail
            hard=True,
            quality=quality,
        )


@pytest.mark.asyncio
async def test_restraint_construction():
    """Test that Restraint construction works."""
    quality = ReferenceDataQuality(
        timeliness=datetime.utcnow(),
        lineage="test",
        fidelity=0.9,
        validity=True,
        linkage="test",
        storage="test",
    )

    restraint = Restraint(
        description="test restraint",
        source="test source",
        hard=False,
        quality=quality,
    )
    assert restraint.description == "test restraint"
    assert restraint.id is not None


@pytest.mark.asyncio
async def test_sat_entry_confidence_validation():
    """Test that SATEntry confidence outside 0-1 raises ValidationError."""
    from shared.models import SATInputsObserved

    with pytest.raises(ValidationError):
        SATEntry(
            agent_id="agent1",
            action="test",
            inputs_observed=SATInputsObserved(),
            interpretation="test",
            selection_rationale="test",
            projected_outcome="test",
            confidence=1.5,  # Outside 0-1 range
        )


@pytest.mark.asyncio
async def test_mission_leg_timing_validation():
    """Test that MissionLeg validates arrival after departure."""
    now = datetime.utcnow()
    with pytest.raises(ValidationError):
        MissionLeg(
            leg_number=1,
            departure_icao="KDOV",
            arrival_icao="LICZ",
            departure_time=now,
            arrival_time=now - timedelta(hours=1),  # Before departure
            altitude_ft=25000,
            airspeed_ktas=450,
            distance_nm=100.0,
            fuel_burn_lbs=5000.0,
        )


@pytest.mark.asyncio
async def test_airfield_ref_icao_validation():
    """Test that AirfieldRef validates 4-char ICAO code."""
    quality = ReferenceDataQuality(
        timeliness=datetime.utcnow(),
        lineage="test",
        fidelity=0.9,
        validity=True,
        linkage="test",
        storage="test",
    )

    with pytest.raises(ValidationError):
        AirfieldRef(
            icao="XX",  # Not 4 characters
            name="test",
            country_code="US",
            elevation_ft=100,
            longest_runway_ft=10000,
            quality=quality,
        )


@pytest.mark.asyncio
async def test_reference_data_quality_fidelity_validation():
    """Test that ReferenceDataQuality validates fidelity 0-1."""
    with pytest.raises(ValidationError):
        ReferenceDataQuality(
            timeliness=datetime.utcnow(),
            lineage="test",
            fidelity=1.5,  # Outside 0-1
            validity=True,
            linkage="test",
            storage="test",
        )


@pytest.mark.asyncio
async def test_planning_session_default_status():
    """Test that PlanningSession default status is INITIATION."""
    session = PlanningSession(
        classification=ClassificationLevel.UNCLASSIFIED,
        pip_id="pip1",
        created_by="test_user",
    )
    from shared.models import SessionStatus
    assert session.status == SessionStatus.INITIATION


@pytest.mark.asyncio
async def test_course_of_action_default_status():
    """Test that CourseOfAction default status is DRAFT."""
    from shared.models import COAStatus
    coa = CourseOfAction(
        session_id="session1",
    )
    assert coa.status == COAStatus.DRAFT


@pytest.mark.asyncio
async def test_simulation_result_pass_result():
    """Test SimulationResult.pass_result when outcome=SUCCESS."""
    result = SimulationResult(
        coa_id="coa1",
        coa_version=1,
        scenario_id="scenario1",
        outcome="SUCCESS",
        measures=COAMeasures(),
        pass_result=True,
    )
    assert result.pass_result is True
    assert result.outcome == "SUCCESS"
