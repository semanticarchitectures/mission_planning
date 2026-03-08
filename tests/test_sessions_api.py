"""Integration tests for sessions API."""

import json
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health_endpoint(test_client: AsyncClient):
    """Test GET /health returns 200."""
    response = await test_client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["version"] == "0.6.0"


@pytest.mark.asyncio
async def test_create_session_without_api_key(test_client: AsyncClient, pip_fixture):
    """Test POST /api/v1/sessions without API key returns 401."""
    response = await test_client.post(
        "/api/v1/sessions",
        content=pip_fixture.model_dump_json(),
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_create_session_with_invalid_api_key(test_client: AsyncClient, pip_fixture):
    """Test POST /api/v1/sessions with invalid API key returns 401."""
    response = await test_client.post(
        "/api/v1/sessions",
        content=pip_fixture.model_dump_json(),
        headers={"Content-Type": "application/json", "X-API-Key": "invalid-key"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_create_session_with_valid_api_key(
    test_client: AsyncClient,
    pip_fixture,
    test_api_key: str,
):
    """Test POST /api/v1/sessions with valid API key returns 201."""
    response = await test_client.post(
        "/api/v1/sessions",
        content=pip_fixture.model_dump_json(),
        headers={"Content-Type": "application/json", "X-API-Key": test_api_key},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["id"] is not None
    assert data["pip_id"] == pip_fixture.id
    assert data["status"] == "INITIATION"


@pytest.mark.asyncio
async def test_get_session(
    test_client: AsyncClient,
    pip_fixture,
    test_api_key: str,
):
    """Test GET /api/v1/sessions/{id} returns the created session."""
    # Create session
    create_response = await test_client.post(
        "/api/v1/sessions",
        content=pip_fixture.model_dump_json(),
        headers={"Content-Type": "application/json", "X-API-Key": test_api_key},
    )
    session_id = create_response.json()["id"]

    # Get session
    get_response = await test_client.get(
        f"/api/v1/sessions/{session_id}",
        headers={"X-API-Key": test_api_key},
    )
    assert get_response.status_code == 200
    data = get_response.json()
    assert data["id"] == session_id


@pytest.mark.asyncio
async def test_get_session_not_found(test_client: AsyncClient, test_api_key: str):
    """Test GET /api/v1/sessions/{id} for nonexistent id returns 404."""
    response = await test_client.get(
        "/api/v1/sessions/nonexistent",
        headers={"X-API-Key": test_api_key},
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_validate_pip_valid(
    test_client: AsyncClient,
    pip_fixture,
    test_api_key: str,
):
    """Test GET /api/v1/sessions/{id}/pip/validation on valid PIP."""
    # Create session
    create_response = await test_client.post(
        "/api/v1/sessions",
        content=pip_fixture.model_dump_json(),
        headers={"Content-Type": "application/json", "X-API-Key": test_api_key},
    )
    session_id = create_response.json()["id"]

    # Validate PIP
    response = await test_client.get(
        f"/api/v1/sessions/{session_id}/pip/validation",
        headers={"X-API-Key": test_api_key},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is True
    assert len(data["issues"]) == 0


@pytest.mark.asyncio
async def test_analyze_session(
    test_client: AsyncClient,
    pip_fixture,
    test_api_key: str,
):
    """Test POST /api/v1/sessions/{id}/analyze transitions to MISSION_ANALYSIS."""
    # Create session
    create_response = await test_client.post(
        "/api/v1/sessions",
        content=pip_fixture.model_dump_json(),
        headers={"Content-Type": "application/json", "X-API-Key": test_api_key},
    )
    session_id = create_response.json()["id"]

    # Analyze
    analyze_response = await test_client.post(
        f"/api/v1/sessions/{session_id}/analyze",
        headers={"X-API-Key": test_api_key},
    )
    assert analyze_response.status_code == 200
    data = analyze_response.json()
    assert "job_id" in data
    assert data["status"] == "queued"

    # Verify status changed
    get_response = await test_client.get(
        f"/api/v1/sessions/{session_id}",
        headers={"X-API-Key": test_api_key},
    )
    assert get_response.json()["status"] == "MISSION_ANALYSIS"


@pytest.mark.asyncio
async def test_get_analysis(
    test_client: AsyncClient,
    pip_fixture,
    test_api_key: str,
):
    """Test GET /api/v1/sessions/{id}/analysis returns analysis after analyze."""
    # Create session
    create_response = await test_client.post(
        "/api/v1/sessions",
        content=pip_fixture.model_dump_json(),
        headers={"Content-Type": "application/json", "X-API-Key": test_api_key},
    )
    session_id = create_response.json()["id"]

    # Analyze
    await test_client.post(
        f"/api/v1/sessions/{session_id}/analyze",
        headers={"X-API-Key": test_api_key},
    )

    # Get analysis
    response = await test_client.get(
        f"/api/v1/sessions/{session_id}/analysis",
        headers={"X-API-Key": test_api_key},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["session_id"] == session_id
    assert len(data["specified_tasks"]) > 0
    assert len(data["ccirs"]) > 0
