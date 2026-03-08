"""FRAGORD API router."""

import json
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from typing import Optional

from shared.models import (
    FRAGORD,
    PlanChange,
    CourseOfAction,
)
from apps.planning_api.database import get_db
from apps.planning_api.auth import require_api_key
from apps.planning_api.event_bus import event_bus, PlanningEvent
from apps.planning_api.models.db_models import PlanningSessionDB, FRAGORDDB
from agents.fragord_pipeline.pipeline import FRAGORDPipeline

router = APIRouter(prefix="/api/v1", tags=["fragord"])


class CreateFRAGORDRequest(BaseModel):
    """Request to create a FRAGORD."""
    changes: list[dict]
    issued_by: str = "planner"


class ApplyFRAGORDRequest(BaseModel):
    """Request to apply a FRAGORD."""
    pass


@router.post("/sessions/{session_id}/fragord", response_model=dict)
async def create_fragord(
    session_id: str = Path(...),
    request: CreateFRAGORDRequest = None,
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> dict:
    """Create a FRAGORD from detected changes."""
    result = await db.execute(
        select(PlanningSessionDB).where(PlanningSessionDB.id == session_id)
    )
    db_session = result.scalar_one_or_none()
    
    if not db_session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Get selected COA
    if not db_session.selected_coa_id:
        raise HTTPException(status_code=400, detail="No COA selected")
    
    coas_data = json.loads(db_session.courses_of_action_json) if db_session.courses_of_action_json else []
    coa = None
    for coa_data in coas_data:
        if coa_data.get("id") == db_session.selected_coa_id:
            coa = CourseOfAction(**coa_data)
            break
    
    if not coa:
        raise HTTPException(status_code=404, detail="Selected COA not found")
    
    # Create PlanChange objects from request
    changes = []
    for change_dict in request.changes:
        changes.append(PlanChange(**change_dict))
    
    # Create FRAGORD
    pipeline = FRAGORDPipeline()
    fragord = pipeline.create_fragord(
        session_id=session_id,
        original_coa=coa,
        changes=changes,
        issued_by=request.issued_by
    )
    
    # Store FRAGORD in DB
    fragord_db = FRAGORDDB(
        id=fragord.id,
        session_id=session_id,
        fragord_json=fragord.model_dump_json(),
        issued_by=request.issued_by,
        effective_time=fragord.effective_date if hasattr(fragord, 'effective_date') else None,
    )
    db.add(fragord_db)
    await db.commit()
    
    return fragord.model_dump()


@router.get("/sessions/{session_id}/fragords")
async def list_fragords(
    session_id: str = Path(...),
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> dict:
    """List all FRAGORDs for a session."""
    result = await db.execute(
        select(FRAGORDDB).where(FRAGORDDB.session_id == session_id)
    )
    db_fragords = result.scalars().all()
    
    fragords = []
    for db_fragord in db_fragords:
        fragord = FRAGORD.model_validate_json(db_fragord.fragord_json)
        fragords.append(fragord.model_dump())
    
    return {"fragords": fragords}


@router.get("/sessions/{session_id}/fragords/{fragord_id}")
async def get_fragord(
    session_id: str = Path(...),
    fragord_id: str = Path(...),
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> dict:
    """Get a specific FRAGORD."""
    result = await db.execute(
        select(FRAGORDDB).where(
            (FRAGORDDB.id == fragord_id) & (FRAGORDDB.session_id == session_id)
        )
    )
    db_fragord = result.scalar_one_or_none()
    
    if not db_fragord:
        raise HTTPException(status_code=404, detail="FRAGORD not found")
    
    fragord = FRAGORD.model_validate_json(db_fragord.fragord_json)
    return fragord.model_dump()


@router.post("/sessions/{session_id}/fragords/{fragord_id}/apply")
async def apply_fragord(
    session_id: str = Path(...),
    fragord_id: str = Path(...),
    request: ApplyFRAGORDRequest = None,
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> dict:
    """Apply a FRAGORD to the selected COA."""
    result = await db.execute(
        select(FRAGORDDB).where(
            (FRAGORDDB.id == fragord_id) & (FRAGORDDB.session_id == session_id)
        )
    )
    db_fragord = result.scalar_one_or_none()
    
    if not db_fragord:
        raise HTTPException(status_code=404, detail="FRAGORD not found")
    
    fragord = FRAGORD.model_validate_json(db_fragord.fragord_json)
    
    result = await db.execute(
        select(PlanningSessionDB).where(PlanningSessionDB.id == session_id)
    )
    db_session = result.scalar_one_or_none()
    
    if not db_session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    if not db_session.selected_coa_id:
        raise HTTPException(status_code=400, detail="No COA selected")
    
    coas_data = json.loads(db_session.courses_of_action_json) if db_session.courses_of_action_json else []
    original_coa = None
    for coa_data in coas_data:
        if coa_data.get("id") == db_session.selected_coa_id:
            original_coa = CourseOfAction(**coa_data)
            break
    
    if not original_coa:
        raise HTTPException(status_code=404, detail="Selected COA not found")
    
    # Apply FRAGORD
    pipeline = FRAGORDPipeline()
    new_coa = pipeline.apply_fragord(original_coa, fragord)
    
    # Add new COA to session
    coas_data.append(new_coa.model_dump())
    db_session.courses_of_action_json = json.dumps(coas_data)
    db_session.selected_coa_id = new_coa.id
    await db.commit()
    
    # Publish event
    await event_bus.publish(PlanningEvent(
        event_type="fragord_applied",
        session_id=session_id,
        payload={
            "fragord_id": fragord_id,
            "new_coa_id": new_coa.id,
            "version": new_coa.version if hasattr(new_coa, 'version') else None,
        }
    ))
    
    return {
        "coa_id": new_coa.id,
        "version": new_coa.version if hasattr(new_coa, 'version') else "1.0",
        "message": f"FRAGORD applied. New COA version: {new_coa.version if hasattr(new_coa, 'version') else '1.0'}"
    }
