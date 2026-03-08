"""Tests for OPORD generation."""
import pytest
import json
from pathlib import Path
from datetime import datetime, timedelta
from shared.models import (
    PlanningInitiationPackage, CourseOfAction, COAStatus,
    MissionLeg, COAMeasures, MOPMeasures, MOEMeasures, MOSMeasures,
)
from shared.models.opord import OperationOrder
from apps.planning_api.opord_generator import OPORDGenerator


def load_pip():
    data = json.loads(Path("fixtures/pip/transatlantic_standard.json").read_text())
    return PlanningInitiationPackage.model_validate(data)


def make_test_coa() -> CourseOfAction:
    dep_time = datetime.utcnow()
    arr_time = dep_time + timedelta(hours=9)
    return CourseOfAction(
        session_id="test-session",
        designator="COA_A",
        status=COAStatus.SELECTED,
        aircraft_type="C5",
        concept_of_operations="C5 direct KDOV to LICZ",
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
            mop=MOPMeasures(actual_fuel_burn_lbs=180000.0, actual_airspeed_ktas=450.0, actual_payload_fraction=0.3),
            moe=MOEMeasures(fuel_stop_achieved=False),
            mos=MOSMeasures(payload_delivered=True, mission_abort=False),
        ),
    )


def test_opord_generation_produces_5_paragraphs():
    gen = OPORDGenerator()
    pip = load_pip()
    coa = make_test_coa()
    opord = gen.generate("session-001", coa, pip)

    assert isinstance(opord, OperationOrder)
    assert opord.paragraph_1_situation is not None
    assert opord.paragraph_2_mission
    assert opord.paragraph_3_execution is not None
    assert opord.paragraph_4_sustainment is not None
    assert opord.paragraph_5_command_signal is not None


def test_opord_mission_paragraph_contains_key_facts():
    gen = OPORDGenerator()
    pip = load_pip()
    coa = make_test_coa()
    opord = gen.generate("session-001", coa, pip)

    assert "C5" in opord.paragraph_2_mission or "KDOV" in opord.paragraph_2_mission


def test_opord_execution_has_leg_summaries():
    gen = OPORDGenerator()
    pip = load_pip()
    coa = make_test_coa()
    opord = gen.generate("session-001", coa, pip)

    assert len(opord.paragraph_3_execution.leg_summaries) >= 1
    assert "KDOV" in opord.paragraph_3_execution.leg_summaries[0]


def test_opord_sustainment_has_cargo_info():
    gen = OPORDGenerator()
    pip = load_pip()
    coa = make_test_coa()
    opord = gen.generate("session-001", coa, pip)

    assert opord.paragraph_4_sustainment.cargo_weight_lbs > 0


def test_opord_dtg_format():
    gen = OPORDGenerator()
    pip = load_pip()
    coa = make_test_coa()
    opord = gen.generate("session-001", coa, pip)

    # DTG format: DDHHMM Z Mon YY e.g. "081200ZMAR26"
    assert len(opord.dtg) >= 11
    assert "Z" in opord.dtg


def test_opord_session_and_coa_ids():
    gen = OPORDGenerator()
    pip = load_pip()
    coa = make_test_coa()
    opord = gen.generate("session-xyz", coa, pip)

    assert opord.session_id == "session-xyz"
    assert opord.coa_id == coa.id
