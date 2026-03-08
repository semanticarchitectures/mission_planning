"""Tests for rate limiter configuration."""

import pytest
from slowapi import Limiter


def test_limiter_configured():
    """Test that limiter is properly configured."""
    from apps.planning_api.rate_limiter import limiter
    assert isinstance(limiter, Limiter)
    assert limiter is not None


def test_limits_defined():
    """Test that rate limits are defined."""
    from apps.planning_api.main import app
    # Verify the app has the limiter attached
    assert hasattr(app.state, "limiter")
    limiter = app.state.limiter
    assert isinstance(limiter, Limiter)
