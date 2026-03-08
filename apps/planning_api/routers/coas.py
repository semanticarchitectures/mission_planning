"""COA development and comparison API router."""

import json
from datetime import datetime
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel

from shared.models import (
    CourseOfAction,
    COAStatus,
    PlanningSession,
    SessionStatus,
    PlanningInitiationPackage,
    MissionAnalysisOutput,
)
from apps.planning_api.database import get_db
from apps.planning_api.models.db_models import PlanningSessionDB, CourseOfActionDB
from apps.planning_api.auth import require_api_key

router = APIRouter(prefix="/api/v1", tags=["coas"])


class COAComparisonReport(BaseModel):
    """Report comparing COAs."""
    session_id: str
    generated_at: datetime
    coa_scores: list[dict]
    recommended_coa_id: str
    recommendation_rationale: str


@router.post("/sessions/{session_id}/develop-coas", response_model=PlanningSession)
async def develop_coas(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> PlanningSession:
    """
    Develop two COAs (COA_A and COA_B) for the planning session.
    Requires session status to be MISSION_ANALYSIS (analysis confirmed).
    """
    # Get session
    result = await db.execute(
        select(PlanningSessionDB).where(PlanningSessionDB.id == session_id)
    )
    db_session = result.scalar_one_or_none()
    
    if not db_session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Check status
    if db_session.status != SessionStatus.MISSION_ANALYSIS.value:
        raise HTTPException(
            status_code=422,
            detail=f"Session must be in MISSION_ANALYSIS status. Current: {db_session.status}"
        )
    
    # Get PIP and mission analysis
    pip = PlanningInitiationPackage.model_validate_json(db_session.pip_json)
    if not db_session.mission_analysis_json:
        raise HTTPException(
            status_code=422,
            detail="Mission analysis not found. Run analysis first."
        )
    analysis = MissionAnalysisOutput.model_validate_json(db_session.mission_analysis_json)
    
    # Run supervisor graph to develop COAs
    from agents.supervisor.graph import build_planning_graph
    
    try:
        # Build graph (no checkpointer for now - Phase 2 synchronous)
        graph = build_planning_graph()
        
        # Initialize state
        state = {
            "session_id": session_id,
            "pip_json": pip.model_dump_json(),
            "mission_analysis_json": analysis.model_dump_json(),
            "coas_json": [],
            "guidance_json": db_session.guidance_json,
            "current_step": "INITIATION",
            "error": None,
            "messages": [],
        }
        
        # Run graph (invoke will go through all nodes)
        final_state = graph.invoke(state)
        
        # Parse COAs from final state
        coas_list = []
        for coa_json in final_state.get("coas_json", []):
            coa = CourseOfAction.model_validate_json(coa_json)
            coas_list.append(coa)
            
            # Save to database
            coa_db = CourseOfActionDB(
                id=coa.id,
                session_id=session_id,
                coa_json=coa.model_dump_json(),
                designator=coa.designator,
                status=COAStatus.DRAFT.value,
                created_at=datetime.utcnow(),
            )
            db.add(coa_db)
        
        # Update session status
        db_session.status = SessionStatus.COA_COMPARISON.value
        db_session.updated_at = datetime.utcnow()
        await db.commit()
        await db.refresh(db_session)
        
        return PlanningSession(
            id=db_session.id,
            classification=db_session.classification,
            pip_id=db_session.pip_id,
            status=SessionStatus(db_session.status),
            created_by=db_session.created_by,
            created_at=db_session.created_at,
            updated_at=db_session.updated_at,
        )
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/sessions/{session_id}/coas", response_model=list[CourseOfAction])
async def get_coas(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> list[CourseOfAction]:
    """Get all COAs for a session."""
    result = await db.execute(
        select(CourseOfActionDB).where(CourseOfActionDB.session_id == session_id)
    )
    coa_records = result.scalars().all()
    
    if not coa_records:
        return []
    
    return [CourseOfAction.model_validate_json(coa.coa_json) for coa in coa_records]


@router.get("/sessions/{session_id}/coas/{coa_id}", response_model=CourseOfAction)
async def get_coa(
    session_id: str,
    coa_id: str,
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> CourseOfAction:
    """Get a specific COA."""
    result = await db.execute(
        select(CourseOfActionDB).where(
            (CourseOfActionDB.session_id == session_id) &
            (CourseOfActionDB.id == coa_id)
        )
    )
    coa_record = result.scalar_one_or_none()
    
    if not coa_record:
        raise HTTPException(status_code=404, detail="COA not found")
    
    return CourseOfAction.model_validate_json(coa_record.coa_json)


@router.get("/sessions/{session_id}/coa-comparison", response_model=COAComparisonReport)
async def get_coa_comparison(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> COAComparisonReport:
    """Get COA comparison report with scoring."""
    result = await db.execute(
        select(CourseOfActionDB).where(CourseOfActionDB.session_id == session_id)
    )
    coa_records = result.scalars().all()
    
    if not coa_records:
        raise HTTPException(status_code=404, detail="No COAs found for session")
    
    coas = [CourseOfAction.model_validate_json(coa.coa_json) for coa in coa_records]
    
    # Score COAs based on measures
    coa_scores = []
    for i, coa in enumerate(coas):
        # Simple scoring: on-time arrival, fuel efficiency, simplicity
        score = 0.0
        strengths = []
        weaknesses = []
        
        # On-time arrival (40%)
        if coa.measures.mos.on_time_arrival:
            score += 40
            strengths.append("On-time arrival")
        else:
            weaknesses.append("Late arrival")
        
        # Payload delivery (30%)
        if coa.measures.mos.payload_delivered:
            score += 30
            strengths.append("Payload delivery confirmed")
        else:
            weaknesses.append("Payload delivery at risk")
        
        # Fuel efficiency (20%)
        if coa.measures.moe.fuel_stop_achieved:
            score += 15
            strengths.append("Fuel stop arranged")
        else:
            score += 20
            strengths.append("Direct routing efficiency")
        
        # Simplicity (10%)
        if len(coa.legs) == 1:
            score += 10
            strengths.append("Simple direct routing")
        elif len(coa.legs) == 2:
            score += 8
        
        coa_scores.append({
            "coa_id": coa.id,
            "designator": coa.designator,
            "score": score,
            "rank": i + 1,
            "strengths": strengths,
            "weaknesses": weaknesses,
        })
    
    # Sort by score and update ranks
    coa_scores.sort(key=lambda x: x["score"], reverse=True)
    for i, coa_score in enumerate(coa_scores):
        coa_score["rank"] = i + 1
    
    recommended = coa_scores[0] if coa_scores else None
    
    return COAComparisonReport(
        session_id=session_id,
        generated_at=datetime.utcnow(),
        coa_scores=coa_scores,
        recommended_coa_id=recommended["coa_id"] if recommended else "",
        recommendation_rationale=f"COA_{recommended['designator']} scores {recommended['score']:.0f} points" if recommended else "No COAs available",
    )


@router.post("/sessions/{session_id}/select-coa", response_model=PlanningSession)
async def select_coa(
    session_id: str,
    coa_id: str,
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> PlanningSession:
    """Planner selects a COA."""
    result = await db.execute(
        select(PlanningSessionDB).where(PlanningSessionDB.id == session_id)
    )
    db_session = result.scalar_one_or_none()
    
    if not db_session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Verify COA exists
    result = await db.execute(
        select(CourseOfActionDB).where(
            (CourseOfActionDB.session_id == session_id) &
            (CourseOfActionDB.id == coa_id)
        )
    )
    coa_record = result.scalar_one_or_none()
    
    if not coa_record:
        raise HTTPException(status_code=404, detail="COA not found")
    
    # Update session
    db_session.selected_coa_id = coa_id
    db_session.status = SessionStatus.COA_SELECTED.value
    db_session.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(db_session)
    
    return PlanningSession(
        id=db_session.id,
        classification=db_session.classification,
        pip_id=db_session.pip_id,
        status=SessionStatus(db_session.status),
        created_by=db_session.created_by,
        created_at=db_session.created_at,
        updated_at=db_session.updated_at,
    )


@router.get("/sessions/{session_id}/crew-scheduling")
async def get_crew_scheduling(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
):
    """Get crew scheduling results for all COAs."""
    raise HTTPException(status_code=404, detail="Not yet computed")


@router.get("/sessions/{session_id}/risk-assessment")
async def get_risk_assessment(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
):
    """Get risk assessment results for all COAs."""
    raise HTTPException(status_code=404, detail="Not yet computed")


@router.get("/sessions/{session_id}/conflict-detection")
async def get_conflict_detection(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
):
    """Get conflict detection results for all COAs."""
    raise HTTPException(status_code=404, detail="Not yet computed")
