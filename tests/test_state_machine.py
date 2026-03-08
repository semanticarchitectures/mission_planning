"""Tests for AFPP planning process state machine."""
import pytest
from shared.models.session import SessionStatus
from apps.planning_api.state_machine import (
    validate_transition, get_allowed_next_states, InvalidTransitionError
)


def test_valid_forward_transition():
    """Valid forward transition should not raise."""
    validate_transition(SessionStatus.INITIATION, SessionStatus.MISSION_ANALYSIS)


def test_valid_cancel_from_any_active_state():
    """Can transition to CANCELLED from any active state."""
    for status in [
        SessionStatus.INITIATION, SessionStatus.MISSION_ANALYSIS,
        SessionStatus.COA_DEVELOPMENT, SessionStatus.COA_WARGAMING,
        SessionStatus.COA_COMPARISON, SessionStatus.COA_APPROVAL,
        SessionStatus.ORDERS_DEVELOPMENT, SessionStatus.APPROVED,
    ]:
        validate_transition(status, SessionStatus.CANCELLED)


def test_invalid_skip_transition():
    """Skipping a state should raise InvalidTransitionError."""
    with pytest.raises(InvalidTransitionError):
        validate_transition(SessionStatus.INITIATION, SessionStatus.COA_DEVELOPMENT)


def test_invalid_backward_transition():
    """Backward transitions should raise InvalidTransitionError."""
    with pytest.raises(InvalidTransitionError):
        validate_transition(SessionStatus.COA_DEVELOPMENT, SessionStatus.INITIATION)


def test_terminal_state_no_transitions():
    """Terminal states should have no onward transitions."""
    with pytest.raises(InvalidTransitionError):
        validate_transition(SessionStatus.EXECUTED, SessionStatus.APPROVED)
    with pytest.raises(InvalidTransitionError):
        validate_transition(SessionStatus.CANCELLED, SessionStatus.INITIATION)


def test_get_allowed_next_states():
    """Should return correct allowed next states."""
    allowed = get_allowed_next_states(SessionStatus.COA_APPROVAL)
    assert SessionStatus.ORDERS_DEVELOPMENT in allowed
    assert SessionStatus.COA_COMPARISON in allowed
    assert SessionStatus.CANCELLED in allowed


def test_rejection_path_from_approval():
    """COA_APPROVAL can transition back to COA_COMPARISON on rejection."""
    validate_transition(SessionStatus.COA_APPROVAL, SessionStatus.COA_COMPARISON)


def test_full_happy_path():
    """Walk the entire happy path without error."""
    happy_path = [
        SessionStatus.INITIATION,
        SessionStatus.MISSION_ANALYSIS,
        SessionStatus.COA_DEVELOPMENT,
        SessionStatus.COA_WARGAMING,
        SessionStatus.COA_COMPARISON,
        SessionStatus.COA_APPROVAL,
        SessionStatus.ORDERS_DEVELOPMENT,
        SessionStatus.APPROVED,
        SessionStatus.EXECUTED,
    ]
    for i in range(len(happy_path) - 1):
        validate_transition(happy_path[i], happy_path[i + 1])
