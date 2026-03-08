"""Tests for FRAGORD Pipeline."""

import pytest
import json
from datetime import datetime, timedelta
from pathlib import Path

from shared.models import (
    PlanningInitiationPackage,
    CourseOfAction,
    PlanChange,
)
from agents.fragord_pipeline.pipeline import FRAGORDPipeline


@pytest.fixture
def test_pip():
    """Load test PIP from fixtures."""
    fixture_path = Path("/sessions/bold-friendly-mendel/mnt/outputs/mission_planning/fixtures/pip/transatlantic_standard.json")
    with open(fixture_path) as f:
        data = json.load(f)
    return PlanningInitiationPackage.model_validate(data)


@pytest.fixture
def test_coa():
    """Create a test COA."""
    return CourseOfAction(
        session_id="test-session",
        designator="COA_A",
        concept_of_operations="Test COA concept"
    )


def test_detect_timing_change(test_pip):
    """Test detecting timing changes."""
    modified_pip = test_pip.model_copy(update={
        "timing": test_pip.timing.model_copy(update={
            "earliest_departure": test_pip.timing.earliest_departure + timedelta(hours=2)
        })
    })
    
    pipeline = FRAGORDPipeline()
    changes = pipeline.detect_changes(test_pip, modified_pip)
    
    assert len(changes) > 0
    timing_changes = [c for c in changes if c.change_type == "TIMING"]
    assert len(timing_changes) > 0
    assert timing_changes[0].field == "earliest_departure"


def test_detect_payload_change(test_pip):
    """Test detecting payload changes."""
    modified_pip = test_pip.model_copy(update={
        "payload": test_pip.payload.model_copy(update={
            "total_weight_lbs": test_pip.payload.total_weight_lbs + 5000.0
        })
    })
    
    pipeline = FRAGORDPipeline()
    changes = pipeline.detect_changes(test_pip, modified_pip)
    
    payload_changes = [c for c in changes if c.change_type == "PAYLOAD"]
    assert len(payload_changes) > 0
    assert payload_changes[0].field == "total_weight_lbs"


def test_detect_no_change(test_pip):
    """Test detecting no changes."""
    pipeline = FRAGORDPipeline()
    changes = pipeline.detect_changes(test_pip, test_pip)
    
    assert len(changes) == 0


def test_create_fragord(test_coa):
    """Test creating a FRAGORD."""
    changes = [
        PlanChange(
            change_type="TIMING",
            field="earliest_departure",
            old_value="2026-01-01T10:00:00",
            new_value="2026-01-01T12:00:00",
            reason="Test change"
        )
    ]
    
    pipeline = FRAGORDPipeline()
    fragord = pipeline.create_fragord(
        session_id="test-session",
        original_coa=test_coa,
        changes=changes
    )
    
    assert fragord.session_id == "test-session"
    assert fragord.base_coa_id == test_coa.id
    assert len(fragord.changes) == 1
    assert "TIMING" in fragord.summary


def test_apply_fragord(test_coa):
    """Test applying a FRAGORD."""
    changes = [
        PlanChange(
            change_type="TIMING",
            field="earliest_departure",
            old_value="2026-01-01T10:00:00",
            new_value="2026-01-01T12:00:00",
            reason="Test change"
        )
    ]
    
    pipeline = FRAGORDPipeline()
    fragord = pipeline.create_fragord(
        session_id="test-session",
        original_coa=test_coa,
        changes=changes
    )
    
    new_coa = pipeline.apply_fragord(test_coa, fragord)
    
    assert new_coa.version == test_coa.version + 1
    assert "FRAGORD" in new_coa.concept_of_operations
    assert len(new_coa.revision_history) > 0
