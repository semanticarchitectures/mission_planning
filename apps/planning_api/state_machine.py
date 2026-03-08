"""AFPP planning process state machine — enforces valid session transitions."""

from shared.models.session import SessionStatus

# Legal forward transitions per AFPP doctrine
ALLOWED_TRANSITIONS: dict[SessionStatus, list[SessionStatus]] = {
    SessionStatus.INITIATION:        [SessionStatus.MISSION_ANALYSIS, SessionStatus.CANCELLED],
    SessionStatus.MISSION_ANALYSIS:  [SessionStatus.COA_DEVELOPMENT, SessionStatus.CANCELLED],
    SessionStatus.COA_DEVELOPMENT:   [SessionStatus.COA_WARGAMING, SessionStatus.CANCELLED],
    SessionStatus.COA_WARGAMING:     [SessionStatus.COA_COMPARISON, SessionStatus.CANCELLED],
    SessionStatus.COA_COMPARISON:    [SessionStatus.COA_APPROVAL, SessionStatus.COA_DEVELOPMENT, SessionStatus.CANCELLED],
    SessionStatus.COA_APPROVAL:      [SessionStatus.ORDERS_DEVELOPMENT, SessionStatus.COA_COMPARISON, SessionStatus.CANCELLED],
    SessionStatus.ORDERS_DEVELOPMENT:[SessionStatus.APPROVED, SessionStatus.CANCELLED],
    SessionStatus.APPROVED:          [SessionStatus.EXECUTED, SessionStatus.CANCELLED],
    SessionStatus.EXECUTED:          [],
    SessionStatus.CANCELLED:         [],
}


class InvalidTransitionError(Exception):
    """Raised when an illegal state transition is attempted."""
    pass


def validate_transition(current: SessionStatus, target: SessionStatus) -> None:
    """Raise InvalidTransitionError if target is not a legal successor of current."""
    allowed = ALLOWED_TRANSITIONS.get(current, [])
    if target not in allowed:
        raise InvalidTransitionError(
            f"Cannot transition from {current.value} to {target.value}. "
            f"Allowed: {[s.value for s in allowed]}"
        )


def get_allowed_next_states(current: SessionStatus) -> list[SessionStatus]:
    """Return the list of states reachable from current."""
    return ALLOWED_TRANSITIONS.get(current, [])
