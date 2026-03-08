"""API key authentication."""

import hashlib
import os
from uuid import uuid4
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from fastapi import HTTPException, Header, Depends
from apps.planning_api.models.db_models import APIKeyDB
from apps.planning_api.database import get_db


def hash_api_key(key: str) -> str:
    """Hash an API key using SHA256."""
    return hashlib.sha256(key.encode()).hexdigest()


def verify_api_key(key: str, stored_hash: str) -> bool:
    """Verify an API key against its hash."""
    return hashlib.sha256(key.encode()).hexdigest() == stored_hash


async def require_api_key(
    x_api_key: str = Header(None),
    db: AsyncSession = Depends(get_db),
) -> str:
    """Dependency to verify API key from X-API-Key header."""
    if not x_api_key:
        raise HTTPException(status_code=401, detail="Missing X-API-Key header")

    key_hash = hash_api_key(x_api_key)
    result = await db.execute(
        select(APIKeyDB).where(
            APIKeyDB.key_hash == key_hash,
            APIKeyDB.active == True,
        )
    )
    api_key_record = result.scalar_one_or_none()

    if not api_key_record:
        raise HTTPException(status_code=401, detail="Invalid API key")

    return api_key_record.client_name


async def create_api_key(client_name: str, db: AsyncSession) -> tuple[str, APIKeyDB]:
    """Create a new API key. Returns (raw_key, db_record)."""
    raw_key = f"sk-{uuid4()}"
    key_hash = hash_api_key(raw_key)

    api_key_record = APIKeyDB(
        id=str(uuid4()),
        key_hash=key_hash,
        client_name=client_name,
        active=True,
    )
    db.add(api_key_record)
    await db.flush()

    return raw_key, api_key_record
