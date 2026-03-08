"""Tests for SSE streaming endpoint.

We use ``?max_events=0`` to make the generator finite: it yields the
``connected`` event then exits cleanly.  This lets httpx's ASGITransport
work normally (it needs ``more_body=False`` to complete the response).

Without ``max_events``, the generator loops forever and httpx's
``handle_async_request`` blocks indefinitely waiting for the body to finish.
"""

import pytest
import json

from apps.planning_api.main import app
from apps.planning_api.database import get_db


@pytest.mark.asyncio
async def test_sse_endpoint_connected_event(test_client, test_api_key, test_session, pip_fixture):
    """Test that the SSE endpoint sends a ``connected`` event immediately.

    Uses ``?max_events=0`` so the generator exits after the initial
    ``connected`` event, keeping the HTTP response finite and compatible
    with httpx's ASGITransport.
    """
    # Create a planning session
    create_resp = await test_client.post(
        "/api/v1/sessions",
        headers={"X-API-Key": test_api_key, "Content-Type": "application/json"},
        content=pip_fixture.model_dump_json(),
    )
    assert create_resp.status_code == 201
    session_id = create_resp.json()["id"]

    # Stream with max_events=0: get connected event then the generator exits
    response = await test_client.get(
        f"/api/v1/sessions/{session_id}/stream?max_events=0",
        headers={"X-API-Key": test_api_key},
    )
    assert response.status_code == 200
    assert "text/event-stream" in response.headers.get("content-type", "")

    # Parse SSE lines — look for the connected event
    lines = response.text.splitlines()
    found_connected = any("connected" in line for line in lines)
    assert found_connected, f"Expected 'connected' event in SSE stream. Got lines: {lines}"


@pytest.mark.asyncio
async def test_sse_invalid_session(test_client, test_api_key):
    """Test that SSE endpoint returns 404 for nonexistent session."""
    response = await test_client.get(
        "/api/v1/sessions/nonexistent_session/stream",
        headers={"X-API-Key": test_api_key}
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_sse_requires_auth(test_client):
    """Test that SSE endpoint requires authentication."""
    response = await test_client.get("/api/v1/sessions/test/stream")
    assert response.status_code == 401 or response.status_code == 403


@pytest.mark.asyncio
async def test_sse_connected_event_data(test_client, test_api_key, pip_fixture):
    """Test that the connected event payload contains the session_id."""
    create_resp = await test_client.post(
        "/api/v1/sessions",
        headers={"X-API-Key": test_api_key, "Content-Type": "application/json"},
        content=pip_fixture.model_dump_json(),
    )
    assert create_resp.status_code == 201
    session_id = create_resp.json()["id"]

    response = await test_client.get(
        f"/api/v1/sessions/{session_id}/stream?max_events=0",
        headers={"X-API-Key": test_api_key},
    )
    assert response.status_code == 200

    # Find the data line after "event: connected"
    lines = response.text.splitlines()
    data_payload = None
    for i, line in enumerate(lines):
        if line.strip() == "event: connected" and i + 1 < len(lines):
            data_line = lines[i + 1]
            if data_line.startswith("data: "):
                data_payload = json.loads(data_line[len("data: "):])
                break

    assert data_payload is not None, f"No data line found after connected event. Lines: {lines}"
    assert data_payload.get("session_id") == session_id
