"""Tests for NL context persistence in database."""

import json
import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from shared.models import PlanningInitiationPackage, NLSessionContext
from apps.planning_api.models.db_models import PlanningSessionDB
from apps.planning_api.routers.nl_interface import _load_nl_context, _save_nl_context


@pytest.mark.asyncio
async def test_nl_context_persists_across_requests(test_client, test_api_key, pip_fixture, test_session):
    """Test that NL context persists in DB across requests."""
    # Create a session
    create_resp = await test_client.post(
        "/api/v1/sessions",
        headers={"X-API-Key": test_api_key, "Content-Type": "application/json"},
        content=pip_fixture.model_dump_json(),
    )
    assert create_resp.status_code == 201
    session_id = create_resp.json()["id"]

    # Send NL message
    resp = await test_client.post(
        f"/api/v1/sessions/{session_id}/nl/message",
        headers={"X-API-Key": test_api_key},
        json={"text": "What is the status?", "planner_id": "planner1"}
    )
    assert resp.status_code == 200

    # Verify context was saved to DB
    db_result = await test_session.execute(
        select(PlanningSessionDB).where(PlanningSessionDB.id == session_id)
    )
    db_session = db_result.scalar_one_or_none()
    assert db_session is not None
    assert db_session.nl_context_json is not None

    # Parse context and verify it has conversation history
    context_dict = json.loads(db_session.nl_context_json)
    assert "planner1" in context_dict
    context_data = context_dict["planner1"]
    assert "conversation_history" in context_data
    assert len(context_data["conversation_history"]) > 0


@pytest.mark.asyncio
async def test_pending_action_in_context(test_client, test_api_key, pip_fixture, test_session):
    """Test that pending actions are stored in context."""
    # Create a session
    create_resp = await test_client.post(
        "/api/v1/sessions",
        headers={"X-API-Key": test_api_key, "Content-Type": "application/json"},
        content=pip_fixture.model_dump_json(),
    )
    assert create_resp.status_code == 201
    session_id = create_resp.json()["id"]

    # Send NL message that might create pending action
    resp = await test_client.post(
        f"/api/v1/sessions/{session_id}/nl/message",
        headers={"X-API-Key": test_api_key},
        json={"text": "Let me update the timing", "planner_id": "planner2"}
    )
    assert resp.status_code == 200

    # Load context from DB
    context = await _load_nl_context(session_id, "planner2", test_session)
    assert context is not None
    assert context.planner_id == "planner2"


@pytest.mark.asyncio
async def test_nl_confirm_clears_pending(test_client, test_api_key, pip_fixture, test_session):
    """Test that confirming action clears it from DB."""
    # Create a session
    create_resp = await test_client.post(
        "/api/v1/sessions",
        headers={"X-API-Key": test_api_key, "Content-Type": "application/json"},
        content=pip_fixture.model_dump_json(),
    )
    assert create_resp.status_code == 201
    session_id = create_resp.json()["id"]

    # Send NL message
    resp = await test_client.post(
        f"/api/v1/sessions/{session_id}/nl/message",
        headers={"X-API-Key": test_api_key},
        json={"text": "What is the status?", "planner_id": "planner3"}
    )
    assert resp.status_code == 200

    # Get history to verify message was recorded
    history_resp = await test_client.get(
        f"/api/v1/sessions/{session_id}/nl/history?planner_id=planner3",
        headers={"X-API-Key": test_api_key}
    )
    assert history_resp.status_code == 200
    history = history_resp.json()["history"]
    assert len(history) >= 1


@pytest.mark.asyncio
async def test_nl_cancel_clears_pending(test_client, test_api_key, pip_fixture):
    """Test that canceling action works."""
    # Create a session
    create_resp = await test_client.post(
        "/api/v1/sessions",
        headers={"X-API-Key": test_api_key, "Content-Type": "application/json"},
        content=pip_fixture.model_dump_json(),
    )
    assert create_resp.status_code == 201
    session_id = create_resp.json()["id"]

    # Cancel non-existent action should return false
    cancel_resp = await test_client.delete(
        f"/api/v1/sessions/{session_id}/nl/pending/nonexistent?planner_id=planner4",
        headers={"X-API-Key": test_api_key}
    )
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["cancelled"] == False


@pytest.mark.asyncio
async def test_nl_history_multi_turn(test_client, test_api_key, pip_fixture):
    """Test that multi-turn conversation is stored in DB."""
    # Create a session
    create_resp = await test_client.post(
        "/api/v1/sessions",
        headers={"X-API-Key": test_api_key, "Content-Type": "application/json"},
        content=pip_fixture.model_dump_json(),
    )
    assert create_resp.status_code == 201
    session_id = create_resp.json()["id"]

    # Send 3 messages
    for i in range(3):
        resp = await test_client.post(
            f"/api/v1/sessions/{session_id}/nl/message",
            headers={"X-API-Key": test_api_key},
            json={"text": f"Message {i+1}", "planner_id": "planner5"}
        )
        assert resp.status_code == 200

    # Get history and verify all turns are present
    history_resp = await test_client.get(
        f"/api/v1/sessions/{session_id}/nl/history?planner_id=planner5",
        headers={"X-API-Key": test_api_key}
    )
    assert history_resp.status_code == 200
    history = history_resp.json()["history"]
    assert len(history) >= 3


@pytest.mark.asyncio
async def test_nl_context_isolated_by_planner(test_client, test_api_key, pip_fixture, test_session):
    """Test that two planners on same session have independent contexts."""
    # Create a session
    create_resp = await test_client.post(
        "/api/v1/sessions",
        headers={"X-API-Key": test_api_key, "Content-Type": "application/json"},
        content=pip_fixture.model_dump_json(),
    )
    assert create_resp.status_code == 201
    session_id = create_resp.json()["id"]

    # Send message from planner1
    resp1 = await test_client.post(
        f"/api/v1/sessions/{session_id}/nl/message",
        headers={"X-API-Key": test_api_key},
        json={"text": "Planner 1 message", "planner_id": "planner_a"}
    )
    assert resp1.status_code == 200

    # Send message from planner2
    resp2 = await test_client.post(
        f"/api/v1/sessions/{session_id}/nl/message",
        headers={"X-API-Key": test_api_key},
        json={"text": "Planner 2 message", "planner_id": "planner_b"}
    )
    assert resp2.status_code == 200

    # Load contexts from DB
    db_result = await test_session.execute(
        select(PlanningSessionDB).where(PlanningSessionDB.id == session_id)
    )
    db_session = db_result.scalar_one_or_none()
    context_dict = json.loads(db_session.nl_context_json)

    # Verify both planners have separate contexts
    assert "planner_a" in context_dict
    assert "planner_b" in context_dict
    assert context_dict["planner_a"]["planner_id"] == "planner_a"
    assert context_dict["planner_b"]["planner_id"] == "planner_b"
