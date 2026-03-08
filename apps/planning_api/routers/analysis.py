"""Mission analysis API router."""

from datetime import datetime
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from shared.models import (
    MissionAnalysisOutput,
    Task,
    CCIR,
    CCIRType,
    EvalCriterion,
    Constraint,
    Restraint,
    ReferenceDataQuality,
)
from apps.planning_api.database import get_db
from apps.planning_api.models.db_models import PlanningSessionDB
from apps.planning_api.auth import require_api_key

router = APIRouter(prefix="/api/v1", tags=["analysis"])


def _create_stub_analysis(session_id: str, pip) -> MissionAnalysisOutput:
    """Create a stub mission analysis output based on PIP."""
    # Create quality reference for constraints
    quality = ReferenceDataQuality(
        timeliness=datetime.utcnow(),
        lineage="PIP Analysis",
        fidelity=0.8,
        validity=True,
        linkage="Extracted from PIP",
        storage="mission_planning_db",
    )

    specified_tasks = [
        Task(
            task_id=str(uuid4()),
            description="Establish flight plan and obtain clearances",
            task_type="SPECIFIED",
            assigned_to=None,
        ),
        Task(
            task_id=str(uuid4()),
            description="Load cargo per manifest",
            task_type="SPECIFIED",
            assigned_to=None,
        ),
    ]

    implied_tasks = [
        Task(
            task_id=str(uuid4()),
            description="Conduct pre-flight inspection",
            task_type="IMPLIED",
            assigned_to=None,
        ),
        Task(
            task_id=str(uuid4()),
            description="Coordinate with ground handling",
            task_type="IMPLIED",
            assigned_to=None,
        ),
    ]

    essential_tasks = [
        Task(
            task_id=str(uuid4()),
            description="Deliver payload to destination",
            task_type="ESSENTIAL",
            assigned_to=None,
        ),
    ]

    constraints = [
        Constraint(
            id=str(uuid4()),
            description="Flight plan must be filed 2 hours before departure",
            source="NOTAM Authority",
            hard=True,
            quality=quality,
        ),
    ]

    restraints = [
        Restraint(
            id=str(uuid4()),
            description="Do not transit restricted airspace",
            source="Regional Air Traffic Control",
            hard=False,
            quality=quality,
        ),
    ]

    ccirs = [
        CCIR(
            id=str(uuid4()),
            ccir_type=CCIRType.PIR,
            question="What is the current weather at destination?",
            associated_decision_point="Departure decision",
            current_answer=None,
            answered_at=None,
        ),
        CCIR(
            id=str(uuid4()),
            ccir_type=CCIRType.FFIR,
            question="Are all crew members current and qualified?",
            associated_decision_point="Crew assignment",
            current_answer=None,
            answered_at=None,
        ),
    ]

    eval_criteria = [
        EvalCriterion(
            criterion_id=str(uuid4()),
            description="On-time delivery to destination",
            weight=0.4,
            measurement_approach="Arrival time vs required arrival",
        ),
        EvalCriterion(
            criterion_id=str(uuid4()),
            description="Fuel efficiency",
            weight=0.3,
            measurement_approach="Actual vs planned fuel burn",
        ),
        EvalCriterion(
            criterion_id=str(uuid4()),
            description="Crew rest compliance",
            weight=0.3,
            measurement_approach="Rest periods meet regs",
        ),
    ]

    return MissionAnalysisOutput(
        session_id=session_id,
        specified_tasks=specified_tasks,
        implied_tasks=implied_tasks,
        essential_tasks=essential_tasks,
        constraints=constraints,
        restraints=restraints,
        ccirs=ccirs,
        facts=[
            f"Origin: {pip.routing.origin.icao}",
            f"Destination: {pip.routing.destination.icao}",
            f"Distance: {pip.routing.distance_nm} nm",
            f"Total payload: {pip.payload.total_weight_lbs} lbs",
            f"Authorized aircraft: {', '.join(pip.available_assets.aircraft_types_authorized)}",
        ],
        assumptions=[
            "Weather will be forecast-able 24 hours prior",
            "Crew availability as listed",
            "No changes to airspace restrictions",
        ],
        problem_statement=(
            f"Plan an airlift mission from {pip.routing.origin.icao} to "
            f"{pip.routing.destination.icao} carrying {pip.payload.total_weight_lbs} lbs "
            f"of cargo, departing as early as {pip.timing.earliest_departure.isoformat()} "
            f"and arriving by {pip.timing.required_arrival.isoformat()}"
        ),
        coa_evaluation_criteria=eval_criteria,
        agent_reasoning=None,
        confirmed_by=None,
        confirmed_at=None,
    )


@router.post("/sessions/{session_id}/analyze")
async def analyze_session(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> dict:
    """Initiate mission analysis for a session."""
    result = await db.execute(
        select(PlanningSessionDB).where(PlanningSessionDB.id == session_id)
    )
    db_session = result.scalar_one_or_none()

    if not db_session:
        raise HTTPException(status_code=404, detail="Session not found")

    from shared.models import PlanningInitiationPackage, SessionStatus

    pip = PlanningInitiationPackage.model_validate_json(db_session.pip_json)

    # Create stub analysis
    analysis = _create_stub_analysis(session_id, pip)

    # Store analysis in DB
    db_session.mission_analysis_json = analysis.model_dump_json()
    db_session.status = SessionStatus.MISSION_ANALYSIS.value
    db_session.updated_at = datetime.utcnow()
    await db.commit()

    return {
        "job_id": str(uuid4()),
        "status": "queued",
    }


@router.get("/sessions/{session_id}/analysis", response_model=MissionAnalysisOutput)
async def get_analysis(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> MissionAnalysisOutput:
    """Retrieve mission analysis output for a session."""
    result = await db.execute(
        select(PlanningSessionDB).where(PlanningSessionDB.id == session_id)
    )
    db_session = result.scalar_one_or_none()

    if not db_session:
        raise HTTPException(status_code=404, detail="Session not found")

    if not db_session.mission_analysis_json:
        raise HTTPException(status_code=404, detail="Analysis not yet available")

    return MissionAnalysisOutput.model_validate_json(db_session.mission_analysis_json)


@router.put("/sessions/{session_id}/analysis", response_model=MissionAnalysisOutput)
async def update_analysis(
    session_id: str,
    analysis: MissionAnalysisOutput,
    db: AsyncSession = Depends(get_db),
    client_name: str = Depends(require_api_key),
) -> MissionAnalysisOutput:
    """Update mission analysis output (planner confirm/edit)."""
    result = await db.execute(
        select(PlanningSessionDB).where(PlanningSessionDB.id == session_id)
    )
    db_session = result.scalar_one_or_none()

    if not db_session:
        raise HTTPException(status_code=404, detail="Session not found")

    analysis.confirmed_by = client_name
    analysis.confirmed_at = datetime.utcnow()

    db_session.mission_analysis_json = analysis.model_dump_json()
    db_session.updated_at = datetime.utcnow()
    await db.commit()

    return analysis
