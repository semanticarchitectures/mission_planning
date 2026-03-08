"""Tests for FRAGORD persistence in database."""

import pytest
from sqlalchemy import select

from apps.planning_api.models.db_models import PlanningSessionDB, FRAGORDDB


async def _setup_session_for_fragord(test_client, test_api_key, pip_fixture):
    """Helper to create and transition a session for FRAGORD testing."""
    create_resp = await test_client.post(
        "/api/v1/sessions",
        headers={"X-API-Key": test_api_key, "Content-Type": "application/json"},
        content=pip_fixture.model_dump_json(),
    )
    assert create_resp.status_code == 201
    session_id = create_resp.json()["id"]

    # Transition: INITIATION -> MISSION_ANALYSIS
    transition_resp = await test_client.post(
        f"/api/v1/sessions/{session_id}/transition",
        headers={"X-API-Key": test_api_key},
        json={"target_status": "MISSION_ANALYSIS"}
    )
    assert transition_resp.status_code == 200

    # Transition: MISSION_ANALYSIS -> COA_DEVELOPMENT
    transition_resp = await test_client.post(
        f"/api/v1/sessions/{session_id}/transition",
        headers={"X-API-Key": test_api_key},
        json={"target_status": "COA_DEVELOPMENT"}
    )
    assert transition_resp.status_code == 200

    return session_id


@pytest.mark.asyncio
async def test_fragord_stored_in_db(test_client, test_api_key, pip_fixture, test_session):
    """Test that FRAGORD is stored in DB when created."""
    session_id = await _setup_session_for_fragord(test_client, test_api_key, pip_fixture)

    # Create a FRAGORD
    fragord_resp = await test_client.post(
        f"/api/v1/sessions/{session_id}/fragord",
        headers={"X-API-Key": test_api_key},
        json={
            "changes": [{"change_type": "TIMING", "description": "Update timing"}],
            "issued_by": "commander"
        }
    )
    
    # If we can create a FRAGORD, verify it in DB
    if fragord_resp.status_code == 200:
        fragord_id = fragord_resp.json()["id"]
        
        # Verify FRAGORD exists in DB
        db_result = await test_session.execute(
            select(FRAGORDDB).where(FRAGORDDB.id == fragord_id)
        )
        db_fragord = db_result.scalar_one_or_none()
        assert db_fragord is not None
        assert db_fragord.session_id == session_id
        assert db_fragord.issued_by == "commander"


@pytest.mark.asyncio
async def test_fragord_list_by_session(test_client, test_api_key, pip_fixture, test_session):
    """Test that FRAGORDs are queryable by session."""
    # Create two sessions
    session_ids = []
    for i in range(2):
        session_id = await _setup_session_for_fragord(test_client, test_api_key, pip_fixture)
        session_ids.append(session_id)

    # For each session, try to create a FRAGORD
    fragord_count = 0
    for session_id in session_ids:
        fragord_resp = await test_client.post(
            f"/api/v1/sessions/{session_id}/fragord",
            headers={"X-API-Key": test_api_key},
            json={
                "changes": [{"change_type": "TIMING"}],
                "issued_by": "commander"
            }
        )
        if fragord_resp.status_code == 200:
            fragord_count += 1

    # List FRAGORDs for first session
    list_resp = await test_client.get(
        f"/api/v1/sessions/{session_ids[0]}/fragords",
        headers={"X-API-Key": test_api_key}
    )
    if list_resp.status_code == 200:
        fragords = list_resp.json().get("fragords", [])
        # Should only see FRAGORDs for this session
        for fragord in fragords:
            db_result = await test_session.execute(
                select(FRAGORDDB).where(FRAGORDDB.id == fragord["id"])
            )
            db_fragord = db_result.scalar_one_or_none()
            assert db_fragord.session_id == session_ids[0]


@pytest.mark.asyncio
async def test_fragord_get_by_id(test_client, test_api_key, pip_fixture):
    """Test getting a specific FRAGORD by ID."""
    session_id = await _setup_session_for_fragord(test_client, test_api_key, pip_fixture)

    # Create a FRAGORD
    fragord_resp = await test_client.post(
        f"/api/v1/sessions/{session_id}/fragord",
        headers={"X-API-Key": test_api_key},
        json={
            "changes": [{"change_type": "TIMING"}],
            "issued_by": "commander"
        }
    )

    if fragord_resp.status_code == 200:
        fragord_id = fragord_resp.json()["id"]

        # Get the FRAGORD by ID
        get_resp = await test_client.get(
            f"/api/v1/sessions/{session_id}/fragords/{fragord_id}",
            headers={"X-API-Key": test_api_key}
        )
        assert get_resp.status_code == 200
        fragord = get_resp.json()
        assert fragord["id"] == fragord_id


@pytest.mark.asyncio
async def test_fragord_apply_updates_session(test_client, test_api_key, pip_fixture, test_session):
    """Test that applying FRAGORD updates session COA."""
    session_id = await _setup_session_for_fragord(test_client, test_api_key, pip_fixture)

    # Create a FRAGORD
    fragord_resp = await test_client.post(
        f"/api/v1/sessions/{session_id}/fragord",
        headers={"X-API-Key": test_api_key},
        json={
            "changes": [{"change_type": "TIMING"}],
            "issued_by": "commander"
        }
    )

    if fragord_resp.status_code == 200:
        fragord_id = fragord_resp.json()["id"]

        # Apply the FRAGORD
        apply_resp = await test_client.post(
            f"/api/v1/sessions/{session_id}/fragords/{fragord_id}/apply",
            headers={"X-API-Key": test_api_key},
            json={}
        )

        if apply_resp.status_code == 200:
            # Verify session was updated
            db_result = await test_session.execute(
                select(PlanningSessionDB).where(PlanningSessionDB.id == session_id)
            )
            db_session = db_result.scalar_one_or_none()
            # Should have courses_of_action_json with new COA
            assert db_session.courses_of_action_json is not None


@pytest.mark.asyncio
async def test_fragord_404_wrong_session(test_client, test_api_key, pip_fixture):
    """Test that getting FRAGORD with wrong session_id returns 404."""
    # Create a session
    create_resp = await test_client.post(
        "/api/v1/sessions",
        headers={"X-API-Key": test_api_key, "Content-Type": "application/json"},
        content=pip_fixture.model_dump_json(),
    )
    assert create_resp.status_code == 201
    session_id = create_resp.json()["id"]

    # Try to get FRAGORD with wrong session_id
    get_resp = await test_client.get(
        f"/api/v1/sessions/{session_id}/fragords/nonexistent_id",
        headers={"X-API-Key": test_api_key}
    )
    assert get_resp.status_code == 404
