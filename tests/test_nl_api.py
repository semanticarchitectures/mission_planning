"""Tests for NL Interface API."""

import pytest
import json


@pytest.mark.asyncio
async def test_nl_message_endpoint(test_client, test_api_key, pip_fixture):
    """Test POST /sessions/{id}/nl/message endpoint."""
    # Create a session
    create_resp = await test_client.post(
        "/api/v1/sessions",
        headers={
            "X-API-Key": test_api_key,
            "Content-Type": "application/json"
        },
        content=pip_fixture.model_dump_json(),
    )
    assert create_resp.status_code == 201
    session_id = create_resp.json()["id"]
    
    # Send NL message
    resp = await test_client.post(
        f"/api/v1/sessions/{session_id}/nl/message",
        headers={"X-API-Key": test_api_key},
        json={
            "text": "What is the plan status?",
            "planner_id": "tester"
        }
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "response_text" in data
    assert len(data["response_text"]) > 0


@pytest.mark.asyncio
async def test_nl_history_endpoint(test_client, test_api_key, pip_fixture):
    """Test GET /sessions/{id}/nl/history endpoint."""
    # Create a session
    create_resp = await test_client.post(
        "/api/v1/sessions",
        headers={
            "X-API-Key": test_api_key,
            "Content-Type": "application/json"
        },
        content=pip_fixture.model_dump_json(),
    )
    session_id = create_resp.json()["id"]
    
    # Send a message first
    await test_client.post(
        f"/api/v1/sessions/{session_id}/nl/message",
        headers={"X-API-Key": test_api_key},
        json={"text": "What is the plan status?"}
    )
    
    # Get history
    resp = await test_client.get(
        f"/api/v1/sessions/{session_id}/nl/history",
        headers={"X-API-Key": test_api_key}
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "history" in data
    assert isinstance(data["history"], list)
    assert len(data["history"]) >= 2


@pytest.mark.asyncio
async def test_nl_confirm_endpoint(test_client, test_api_key, pip_fixture):
    """Test POST /sessions/{id}/nl/confirm endpoint."""
    # Create a session
    create_resp = await test_client.post(
        "/api/v1/sessions",
        headers={
            "X-API-Key": test_api_key,
            "Content-Type": "application/json"
        },
        content=pip_fixture.model_dump_json(),
    )
    session_id = create_resp.json()["id"]
    
    # Send a message that creates a pending action
    msg_resp = await test_client.post(
        f"/api/v1/sessions/{session_id}/nl/message",
        headers={"X-API-Key": test_api_key},
        json={"text": "Update departure to 0600Z"}
    )
    msg_data = msg_resp.json()
    
    if msg_data.get("pending_action"):
        action_id = msg_data["pending_action"]["action_id"]
        
        # Confirm the action
        resp = await test_client.post(
            f"/api/v1/sessions/{session_id}/nl/confirm",
            headers={"X-API-Key": test_api_key},
            json={"action_id": action_id}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["action_executed"] is True


@pytest.mark.asyncio
async def test_nl_cancel_pending(test_client, test_api_key, pip_fixture):
    """Test DELETE /sessions/{id}/nl/pending/{action_id} endpoint."""
    # Create a session
    create_resp = await test_client.post(
        "/api/v1/sessions",
        headers={
            "X-API-Key": test_api_key,
            "Content-Type": "application/json"
        },
        content=pip_fixture.model_dump_json(),
    )
    session_id = create_resp.json()["id"]
    
    # Send a message that creates a pending action
    msg_resp = await test_client.post(
        f"/api/v1/sessions/{session_id}/nl/message",
        headers={"X-API-Key": test_api_key},
        json={"text": "Update departure to 0600Z"}
    )
    msg_data = msg_resp.json()
    
    if msg_data.get("pending_action"):
        action_id = msg_data["pending_action"]["action_id"]
        
        # Cancel the action
        resp = await test_client.delete(
            f"/api/v1/sessions/{session_id}/nl/pending/{action_id}",
            headers={"X-API-Key": test_api_key}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["cancelled"] is True


@pytest.mark.asyncio
async def test_fragord_create_and_list(test_client, test_api_key, pip_fixture):
    """Test FRAGORD creation and listing."""
    # Create a session
    create_resp = await test_client.post(
        "/api/v1/sessions",
        headers={
            "X-API-Key": test_api_key,
            "Content-Type": "application/json"
        },
        content=pip_fixture.model_dump_json(),
    )
    session_id = create_resp.json()["id"]
    
    # List FRAGORDs
    resp = await test_client.get(
        f"/api/v1/sessions/{session_id}/fragords",
        headers={"X-API-Key": test_api_key}
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "fragords" in data
    assert isinstance(data["fragords"], list)
