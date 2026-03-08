"""Natural Language Interface API router."""

import json
from fastapi import APIRouter, Depends, HTTPException, Path, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel, Field
from typing import Optional

from shared.models import (
    NLSessionContext,
    PendingAction,
    CourseOfAction,
    PlanningInitiationPackage,
)
from apps.planning_api.database import get_db
from apps.planning_api.auth import require_api_key
from apps.planning_api.rate_limiter import limiter
from apps.planning_api.event_bus import event_bus, PlanningEvent
from apps.planning_api.models.db_models import PlanningSessionDB
from agents.nl_interface.agent import NLInterfaceAgent, NLInput, NLOutput

router = APIRouter(prefix="/api/v1", tags=["nl-interface"])


class NLMessageRequest(BaseModel):
    """Request body for sending NL message."""
    text: str
    planner_id: str = "default_planner"


class NLMessageResponse(BaseModel):
    """Response body for NL message."""
    response_text: str
    pending_action: Optional[PendingAction] = None
    action_executed: bool = False


class NLConfirmRequest(BaseModel):
    """Request to confirm a pending action."""
    action_id: str


async def _load_nl_context(session_id: str, planner_id: str, db: AsyncSession) -> NLSessionContext:
    """Load NL context from DB, or create new if not found."""
    result = await db.execute(
        select(PlanningSessionDB).where(PlanningSessionDB.id == session_id)
    )
    db_session = result.scalar_one_or_none()
    
    if not db_session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Initialize context if it doesn't exist
    if db_session.nl_context_json:
        try:
            context_dict = json.loads(db_session.nl_context_json)
            if planner_id in context_dict:
                return NLSessionContext.model_validate(context_dict[planner_id])
        except (json.JSONDecodeError, ValueError):
            pass
    
    return NLSessionContext(
        session_id=session_id,
        planner_id=planner_id
    )


async def _save_nl_context(session_id: str, planner_id: str, context: NLSessionContext, db: AsyncSession):
    """Save NL context to DB."""
    result = await db.execute(
        select(PlanningSessionDB).where(PlanningSessionDB.id == session_id)
    )
    db_session = result.scalar_one_or_none()
    
    if not db_session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Load existing contexts
    context_dict = {}
    if db_session.nl_context_json:
        try:
            context_dict = json.loads(db_session.nl_context_json)
        except (json.JSONDecodeError, ValueError):
            pass
    
    # Update context for this planner - use model_dump to serialize properly
    context_dict[planner_id] = json.loads(context.model_dump_json())
    
    # Save back to DB
    db_session.nl_context_json = json.dumps(context_dict)
    await db.commit()


@router.post("/sessions/{session_id}/nl/message", response_model=NLMessageResponse)
@limiter.limit("60/minute")
async def post_nl_message(
    request: Request,
    session_id: str = Path(...),
    nl_request: NLMessageRequest = None,
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> NLMessageResponse:
    """Send a natural language message and receive a response."""
    # Load NL context from DB
    context = await _load_nl_context(session_id, nl_request.planner_id, db)
    
    # Get session to access PIP and COAs
    result = await db.execute(
        select(PlanningSessionDB).where(PlanningSessionDB.id == session_id)
    )
    db_session = result.scalar_one_or_none()
    
    if not db_session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Load PIP
    pip = None
    if db_session.pip_json:
        pip = PlanningInitiationPackage.model_validate_json(db_session.pip_json)
    
    # Load COAs from session
    coas = []
    if db_session.courses_of_action_json:
        coas_data = json.loads(db_session.courses_of_action_json)
        for coa_data in coas_data:
            coas.append(CourseOfAction(**coa_data))
    
    # Run NL agent
    agent = NLInterfaceAgent()
    nl_input = NLInput(
        text=nl_request.text,
        context=context,
        pip=pip,
        coas=coas
    )
    
    result = await agent.run(nl_input)
    output = result.output
    
    # Update context in DB
    await _save_nl_context(session_id, nl_request.planner_id, output.updated_context, db)
    
    # Publish event
    await event_bus.publish(PlanningEvent(
        event_type="nl_response",
        session_id=session_id,
        payload={
            "text": output.response_text,
            "planner_id": nl_request.planner_id,
            "has_pending_action": output.pending_action is not None,
        }
    ))
    
    return NLMessageResponse(
        response_text=output.response_text,
        pending_action=output.pending_action,
        action_executed=output.action_executed
    )


@router.get("/sessions/{session_id}/nl/history")
async def get_nl_history(
    session_id: str = Path(...),
    planner_id: str = "default_planner",
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> dict:
    """Get conversation history for a planner."""
    context = await _load_nl_context(session_id, planner_id, db)
    return {"history": context.conversation_history}


@router.post("/sessions/{session_id}/nl/confirm", response_model=NLMessageResponse)
async def confirm_action(
    session_id: str = Path(...),
    request: NLConfirmRequest = None,
    planner_id: str = "default_planner",
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> NLMessageResponse:
    """Confirm a specific pending action by ID."""
    context = await _load_nl_context(session_id, planner_id, db)
    
    # Find and remove the action
    action_executed = False
    response_text = "Action not found."
    
    for i, pending in enumerate(context.pending_confirmations):
        if pending.action_id == request.action_id:
            description = pending.description
            context.pending_confirmations.pop(i)
            action_executed = True
            response_text = f"Action confirmed: {description}"
            break
    
    # Save context back to DB
    await _save_nl_context(session_id, planner_id, context, db)
    
    return NLMessageResponse(
        response_text=response_text,
        action_executed=action_executed
    )


@router.delete("/sessions/{session_id}/nl/pending/{action_id}")
async def cancel_pending_action(
    session_id: str = Path(...),
    action_id: str = Path(...),
    planner_id: str = "default_planner",
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> dict:
    """Cancel a specific pending action."""
    context = await _load_nl_context(session_id, planner_id, db)
    
    for i, pending in enumerate(context.pending_confirmations):
        if pending.action_id == action_id:
            context.pending_confirmations.pop(i)
            # Save context back to DB
            await _save_nl_context(session_id, planner_id, context, db)
            return {"cancelled": True}
    
    return {"cancelled": False}
