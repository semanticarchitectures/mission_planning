"""Sessions API router."""

import json
import asyncio
from datetime import datetime
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sse_starlette.sse import EventSourceResponse
from shared.models import (
    PlanningInitiationPackage,
    PlanningSession,
    SessionStatus,
)
from apps.planning_api.database import get_db
from apps.planning_api.models.db_models import PlanningSessionDB
from apps.planning_api.auth import require_api_key
from apps.planning_api.event_bus import event_bus, PlanningEvent

router = APIRouter(prefix="/api/v1", tags=["sessions"])


async def _get_session_or_404(session_id: str, db: AsyncSession) -> PlanningSessionDB:
    """Helper to get a session or raise 404."""
    result = await db.execute(
        select(PlanningSessionDB).where(PlanningSessionDB.id == session_id)
    )
    db_session = result.scalar_one_or_none()
    if not db_session:
        raise HTTPException(status_code=404, detail="Session not found")
    return db_session


@router.post("/sessions", response_model=PlanningSession, status_code=201)
async def create_session(
    pip: PlanningInitiationPackage,
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> PlanningSession:
    """Create a new planning session from a PIP."""
    session_id = str(uuid4())

    db_session = PlanningSessionDB(
        id=session_id,
        classification=pip.classification,
        pip_id=pip.id,
        pip_json=pip.model_dump_json(),
        status=SessionStatus.INITIATION.value,
        created_by=client_name,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.add(db_session)
    await db.commit()
    await db.refresh(db_session)

    return PlanningSession(
        id=session_id,
        classification=pip.classification,
        pip_id=pip.id,
        status=SessionStatus.INITIATION,
        created_by=client_name,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )


@router.get("/sessions/{session_id}", response_model=PlanningSession)
async def get_session(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> PlanningSession:
    """Retrieve a planning session."""
    result = await db.execute(
        select(PlanningSessionDB).where(PlanningSessionDB.id == session_id)
    )
    db_session = result.scalar_one_or_none()

    if not db_session:
        raise HTTPException(status_code=404, detail="Session not found")

    mission_analysis = None
    if db_session.mission_analysis_json:
        from shared.models import MissionAnalysisOutput
        mission_analysis = MissionAnalysisOutput.model_validate_json(
            db_session.mission_analysis_json
        )

    return PlanningSession(
        id=db_session.id,
        classification=db_session.classification,
        pip_id=db_session.pip_id,
        status=SessionStatus(db_session.status),
        mission_analysis_output=mission_analysis,
        created_by=db_session.created_by,
        created_at=db_session.created_at,
        updated_at=db_session.updated_at,
    )


@router.get("/sessions/{session_id}/pip", response_model=PlanningInitiationPackage)
async def get_session_pip(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> PlanningInitiationPackage:
    """Retrieve the PIP for a session."""
    result = await db.execute(
        select(PlanningSessionDB).where(PlanningSessionDB.id == session_id)
    )
    db_session = result.scalar_one_or_none()

    if not db_session:
        raise HTTPException(status_code=404, detail="Session not found")

    return PlanningInitiationPackage.model_validate_json(db_session.pip_json)


@router.put("/sessions/{session_id}/pip", response_model=PlanningSession)
async def update_session_pip(
    session_id: str,
    pip: PlanningInitiationPackage,
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> PlanningSession:
    """Update the PIP for a session (only if status=INITIATION)."""
    result = await db.execute(
        select(PlanningSessionDB).where(PlanningSessionDB.id == session_id)
    )
    db_session = result.scalar_one_or_none()

    if not db_session:
        raise HTTPException(status_code=404, detail="Session not found")

    if db_session.status != SessionStatus.INITIATION.value:
        raise HTTPException(
            status_code=400,
            detail="Can only update PIP when status is INITIATION",
        )

    db_session.pip_json = pip.model_dump_json()
    db_session.pip_id = pip.id
    db_session.updated_at = datetime.utcnow()
    await db.commit()

    return PlanningSession(
        id=db_session.id,
        classification=db_session.classification,
        pip_id=db_session.pip_id,
        status=SessionStatus(db_session.status),
        created_by=db_session.created_by,
        created_at=db_session.created_at,
        updated_at=db_session.updated_at,
    )


@router.get("/sessions/{session_id}/pip/validation")
async def validate_pip(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> dict:
    """Validate the PIP for a session."""
    result = await db.execute(
        select(PlanningSessionDB).where(PlanningSessionDB.id == session_id)
    )
    db_session = result.scalar_one_or_none()

    if not db_session:
        raise HTTPException(status_code=404, detail="Session not found")

    pip = PlanningInitiationPackage.model_validate_json(db_session.pip_json)
    issues = []

    # Payload weight consistency
    cargo_weight = sum(item.weight_lbs for item in pip.payload.cargo_items)
    passenger_weight = pip.payload.passengers.count * 220
    expected_total = cargo_weight + passenger_weight
    if abs(pip.payload.total_weight_lbs - expected_total) > 0.01:
        issues.append("Payload weight inconsistency")

    # Timing order
    if pip.timing.required_arrival <= pip.timing.earliest_departure:
        issues.append("Required arrival must be after earliest departure")

    # Hard constraints have sources
    for constraint in pip.constraints:
        if constraint.hard and not constraint.source:
            issues.append(f"Hard constraint {constraint.id} missing source")

    # At least one aircraft type authorized
    if not pip.available_assets.aircraft_types_authorized:
        issues.append("No aircraft types authorized")

    return {
        "valid": len(issues) == 0,
        "issues": issues,
    }


@router.get("/sessions", response_model=list[dict])
async def list_sessions(
    status: str = Query(None),
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> list[dict]:
    """List planning sessions."""
    query = select(PlanningSessionDB)
    if status:
        query = query.where(PlanningSessionDB.status == status)

    result = await db.execute(query)
    db_sessions = result.scalars().all()

    return [
        {
            "id": s.id,
            "status": s.status,
            "created_at": s.created_at,
            "pip_id": s.pip_id,
            "priority": "ROUTINE",  # Placeholder
        }
        for s in db_sessions
    ]


@router.post("/sessions/{session_id}/transition", response_model=PlanningSession)
async def transition_session(
    session_id: str,
    body: dict,
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> PlanningSession:
    """Advance or revert session to a new AFPP state.
    
    Body format:
    {
        "target_status": "COA_DEVELOPMENT",
        "reason": "optional reason for transition"
    }
    """
    from apps.planning_api.state_machine import validate_transition, InvalidTransitionError
    
    result = await db.execute(
        select(PlanningSessionDB).where(PlanningSessionDB.id == session_id)
    )
    db_session = result.scalar_one_or_none()

    if not db_session:
        raise HTTPException(status_code=404, detail="Session not found")

    current_status = SessionStatus(db_session.status)
    
    try:
        target_status_str = body.get("target_status", "")
        target_status = SessionStatus(target_status_str)
    except (ValueError, KeyError):
        raise HTTPException(
            status_code=422,
            detail=f"Invalid target_status: {target_status_str}"
        )

    try:
        validate_transition(current_status, target_status)
    except InvalidTransitionError as e:
        raise HTTPException(status_code=422, detail=str(e))

    old_status = db_session.status
    db_session.status = target_status.value
    db_session.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(db_session)

    # Publish event
    await event_bus.publish(PlanningEvent(
        event_type="status_changed",
        session_id=session_id,
        payload={
            "old_status": old_status,
            "new_status": target_status.value,
            "reason": body.get("reason", ""),
        }
    ))

    return PlanningSession(
        id=db_session.id,
        classification=db_session.classification,
        pip_id=db_session.pip_id,
        status=SessionStatus(db_session.status),
        created_by=db_session.created_by,
        created_at=db_session.created_at,
        updated_at=db_session.updated_at,
    )


@router.post("/sessions/{session_id}/generate-opord")
async def generate_opord(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> dict:
    """Generate OPORD for the session's selected COA.
    
    Session must be in ORDERS_DEVELOPMENT or APPROVED status.
    """
    from apps.planning_api.opord_generator import OPORDGenerator
    
    result = await db.execute(
        select(PlanningSessionDB).where(PlanningSessionDB.id == session_id)
    )
    db_session = result.scalar_one_or_none()

    if not db_session:
        raise HTTPException(status_code=404, detail="Session not found")

    current_status = SessionStatus(db_session.status)
    allowed_statuses = [SessionStatus.ORDERS_DEVELOPMENT, SessionStatus.APPROVED]
    
    if current_status not in allowed_statuses:
        raise HTTPException(
            status_code=422,
            detail=f"OPORD generation only allowed in ORDERS_DEVELOPMENT or APPROVED status; current: {current_status.value}"
        )

    # Load the PIP
    pip = PlanningInitiationPackage.model_validate_json(db_session.pip_json)

    # Build or stub the COA
    if db_session.selected_coa_id:
        # Load from selected_coa_id if available
        # For now, we'll create a stub COA from the selected ID
        from shared.models import CourseOfAction, COAStatus, MissionLeg
        from datetime import timedelta
        
        coa_id = db_session.selected_coa_id
        aircraft_type = "C5"  # Default
        
        # Try to extract from courses_of_action_json if it exists
        if db_session.courses_of_action_json:
            try:
                coas_list = json.loads(db_session.courses_of_action_json)
                selected = next((c for c in coas_list if c.get("id") == coa_id), None)
                if selected:
                    aircraft_type = selected.get("aircraft_type", "C5")
            except:
                pass
    else:
        # Create stub COA from PIP
        from shared.models import CourseOfAction, COAStatus, MissionLeg
        from datetime import timedelta
        
        coa_id = "stub"
        aircraft_type = "C5"
        
        dep_time = pip.timing.earliest_departure
        distance = getattr(pip.routing, 'distance_nm', 4576.0)
        duration_hours = distance / 450.0  # Approx
        arr_time = dep_time + timedelta(hours=duration_hours)
        
        legs = [MissionLeg(
            leg_number=1,
            departure_icao=pip.routing.origin.icao,
            arrival_icao=pip.routing.destination.icao,
            departure_time=dep_time,
            arrival_time=arr_time,
            altitude_ft=37000,
            airspeed_ktas=450,
            distance_nm=distance,
            fuel_burn_lbs=180000.0,
        )]
        
        from shared.models import COAMeasures, MOPMeasures, MOEMeasures, MOSMeasures
        
        coa = CourseOfAction(
            session_id=session_id,
            designator="COA_STUB",
            status=COAStatus.DRAFT,
            aircraft_type=aircraft_type,
            concept_of_operations=f"Generated from PIP: {pip.routing.origin.icao} to {pip.routing.destination.icao}",
            legs=legs,
            measures=COAMeasures(
                mop=MOPMeasures(actual_fuel_burn_lbs=180000.0),
                moe=MOEMeasures(fuel_stop_achieved=False),
                mos=MOSMeasures(payload_delivered=True),
            ),
        )

    # For stub/existing COA case, reconstruct it
    if not isinstance(coa, CourseOfAction):
        from shared.models import CourseOfAction, COAStatus, MissionLeg, COAMeasures, MOPMeasures, MOEMeasures, MOSMeasures
        from datetime import timedelta
        
        dep_time = pip.timing.earliest_departure
        distance = getattr(pip.routing, 'distance_nm', 4576.0)
        duration_hours = distance / 450.0
        arr_time = dep_time + timedelta(hours=duration_hours)
        
        legs = [MissionLeg(
            leg_number=1,
            departure_icao=pip.routing.origin.icao,
            arrival_icao=pip.routing.destination.icao,
            departure_time=dep_time,
            arrival_time=arr_time,
            altitude_ft=37000,
            airspeed_ktas=450,
            distance_nm=distance,
            fuel_burn_lbs=180000.0,
        )]
        
        coa = CourseOfAction(
            session_id=session_id,
            designator="COA_STUB",
            status=COAStatus.DRAFT,
            aircraft_type=aircraft_type,
            concept_of_operations=f"Generated from PIP: {pip.routing.origin.icao} to {pip.routing.destination.icao}",
            legs=legs,
            measures=COAMeasures(
                mop=MOPMeasures(actual_fuel_burn_lbs=180000.0),
                moe=MOEMeasures(fuel_stop_achieved=False),
                mos=MOSMeasures(payload_delivered=True),
            ),
        )

    # Generate OPORD
    generator = OPORDGenerator()
    opord = generator.generate(session_id, coa, pip)

    # Store in DB
    db_session.approved_opord_json = opord.model_dump_json()
    db_session.updated_at = datetime.utcnow()
    await db.commit()

    return opord.model_dump(mode="json")


@router.get("/sessions/{session_id}/stream")
async def stream_session_events(
    session_id: str,
    client_name: str = Depends(require_api_key),
    db: AsyncSession = Depends(get_db),
    max_events: int = Query(None, description="Stop after N events (for testing)"),
):
    """SSE stream of planning events for a session.

    Streams Server-Sent Events for the given session.  In production the
    stream runs indefinitely; pass ``?max_events=N`` to cap the number of
    *post-connected* events — useful in tests to keep the response finite.
    """
    # Verify session exists
    await _get_session_or_404(session_id, db)

    async def event_generator():
        import anyio
        q = event_bus.subscribe(session_id)
        try:
            # Send initial connected event (not counted against max_events)
            yield {"event": "connected", "data": json.dumps({"session_id": session_id})}
            events_sent = 0
            while max_events is None or events_sent < max_events:
                # Use anyio's cancel scope so that client disconnects (propagated
                # via anyio task-group cancellation) correctly interrupt the wait.
                # asyncio.wait_for() does not reliably honour anyio cancellation.
                received: list[PlanningEvent] = []
                with anyio.move_on_after(30.0):
                    received.append(await q.get())
                if received:
                    event = received[0]
                    yield {"event": event.event_type, "data": json.dumps(event.payload)}
                    events_sent += 1
                else:
                    yield {"event": "heartbeat", "data": "{}"}
        finally:
            event_bus.unsubscribe(session_id, q)

    return EventSourceResponse(event_generator())
