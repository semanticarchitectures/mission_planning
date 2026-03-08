"""Pytest configuration and fixtures."""

import os
import json
import pytest
import pytest_asyncio
from datetime import datetime
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from httpx import AsyncClient, ASGITransport

# Set in-memory database for tests
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"

from shared.models import PlanningInitiationPackage
from apps.planning_api.main import app
from apps.planning_api.database import Base, get_db, init_db
from apps.planning_api.auth import create_api_key
from apps.planning_api.models.db_models import APIKeyDB


@pytest_asyncio.fixture
async def pip_fixture() -> PlanningInitiationPackage:
    """Load and return the transatlantic_standard.json as PlanningInitiationPackage."""
    fixture_path = "/sessions/bold-friendly-mendel/mnt/outputs/mission_planning/fixtures/pip/transatlantic_standard.json"
    with open(fixture_path, "r") as f:
        data = json.load(f)
    return PlanningInitiationPackage(**data)


@pytest_asyncio.fixture
async def test_engine():
    """Create test database engine."""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
        future=True,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def test_session(test_engine):
    """Create test database session."""
    async_session = async_sessionmaker(
        test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        future=True,
    )
    async with async_session() as session:
        yield session


@pytest_asyncio.fixture
async def test_api_key(test_session) -> str:
    """Create a test API key and return the raw key."""
    raw_key, record = await create_api_key("test-client", test_session)
    await test_session.commit()
    return raw_key


@pytest_asyncio.fixture
async def test_client(test_session):
    """Create an async httpx TestClient for the FastAPI app."""
    async def override_get_db():
        yield test_session

    app.dependency_overrides[get_db] = override_get_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client

    app.dependency_overrides.clear()


# Configure pytest-asyncio
pytest_plugins = ("pytest_asyncio",)
