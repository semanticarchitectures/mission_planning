"""Phase 5 API integration tests: state machine transitions and OPORD generation."""
import pytest


@pytest.mark.asyncio
async def test_transition_valid(test_client, test_api_key, pip_fixture):
    """Valid state transition succeeds."""
    # Create session
    create_resp = await test_client.post(
        "/api/v1/sessions",
        headers={"X-API-Key": test_api_key},
        json=pip_fixture.model_dump(mode="json"),
    )
    assert create_resp.status_code == 201
    session_id = create_resp.json()["id"]

    # Transition to MISSION_ANALYSIS
    resp = await test_client.post(
        f"/api/v1/sessions/{session_id}/transition",
        headers={"X-API-Key": test_api_key},
        json={"target_status": "MISSION_ANALYSIS", "reason": "Analysis started"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "MISSION_ANALYSIS"


@pytest.mark.asyncio
async def test_transition_invalid_skip(test_client, test_api_key, pip_fixture):
    """Invalid transition (skip a state) returns 422."""
    create_resp = await test_client.post(
        "/api/v1/sessions",
        headers={"X-API-Key": test_api_key},
        json=pip_fixture.model_dump(mode="json"),
    )
    session_id = create_resp.json()["id"]

    # Try to skip from INITIATION directly to COA_DEVELOPMENT
    resp = await test_client.post(
        f"/api/v1/sessions/{session_id}/transition",
        headers={"X-API-Key": test_api_key},
        json={"target_status": "COA_DEVELOPMENT"},
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_generate_opord_requires_correct_status(test_client, test_api_key, pip_fixture):
    """OPORD generation fails if session is not in ORDERS_DEVELOPMENT or APPROVED."""
    create_resp = await test_client.post(
        "/api/v1/sessions",
        headers={"X-API-Key": test_api_key},
        json=pip_fixture.model_dump(mode="json"),
    )
    session_id = create_resp.json()["id"]

    # Try to generate OPORD from INITIATION status — should fail
    resp = await test_client.post(
        f"/api/v1/sessions/{session_id}/generate-opord",
        headers={"X-API-Key": test_api_key},
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_generate_opord_after_transition_to_orders_development(test_client, test_api_key, pip_fixture):
    """OPORD generation succeeds after transitioning to ORDERS_DEVELOPMENT."""
    create_resp = await test_client.post(
        "/api/v1/sessions",
        headers={"X-API-Key": test_api_key},
        json=pip_fixture.model_dump(mode="json"),
    )
    session_id = create_resp.json()["id"]

    # Walk through states to ORDERS_DEVELOPMENT
    for target in ["MISSION_ANALYSIS", "COA_DEVELOPMENT", "COA_WARGAMING",
                   "COA_COMPARISON", "COA_APPROVAL", "ORDERS_DEVELOPMENT"]:
        t_resp = await test_client.post(
            f"/api/v1/sessions/{session_id}/transition",
            headers={"X-API-Key": test_api_key},
            json={"target_status": target},
        )
        assert t_resp.status_code == 200, f"Transition to {target} failed: {t_resp.json()}"

    # Now generate OPORD
    opord_resp = await test_client.post(
        f"/api/v1/sessions/{session_id}/generate-opord",
        headers={"X-API-Key": test_api_key},
    )
    assert opord_resp.status_code == 200
    opord = opord_resp.json()
    assert "paragraph_2_mission" in opord
    assert "paragraph_3_execution" in opord
