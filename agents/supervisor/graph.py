"""LangGraph planning graph orchestrating all agents."""

import uuid
from datetime import datetime
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import interrupt

from agents.supervisor.state import PlanningGraphState
from agents.mission_analysis.agent import MissionAnalysisAgent
from agents.aircraft_matching.agent import AircraftMatchingAgent, AircraftMatchingInput
from agents.route_planning.agent import RoutePlanningAgent, RoutePlanningInput
from agents.fuel_planning.agent import FuelPlanningAgent, FuelPlanningInput
from agents.crew_scheduling.agent import CrewSchedulingAgent, CrewSchedulingInput
from agents.risk_assessment.agent import RiskAssessmentAgent, RiskAssessmentInput
from agents.conflict_detection.agent import ConflictDetectionAgent, ConflictDetectionInput
from agents.coa_scoring.agent import COAScoringAgent, COAScoringInput
from agents.physics import fuel_burn_per_nm, AIRCRAFT_PERF
from shared.models import (
    PlanningInitiationPackage,
    MissionAnalysisOutput,
    CourseOfAction,
    COAStatus,
    MissionLeg,
    COAMeasures,
    MOPMeasures,
    MOEMeasures,
    MOSMeasures,
    PlannerGuidance,
    AgentReasoningTrace,
)


async def mission_analysis_node(state: PlanningGraphState) -> PlanningGraphState:
    """Execute mission analysis."""
    pip = PlanningInitiationPackage.model_validate_json(state["pip_json"])
    guidance = PlannerGuidance.model_validate_json(state["guidance_json"]) if state.get("guidance_json") else None
    
    agent = MissionAnalysisAgent()
    result = await agent.run(pip, guidance)
    result.output.session_id = state["session_id"]
    
    return {
        **state,
        "mission_analysis_json": result.output.model_dump_json(),
        "current_step": "MISSION_ANALYSIS",
    }


async def human_review_node(state: PlanningGraphState) -> PlanningGraphState:
    """HIL interrupt: pause and wait for planner confirmation."""
    value = interrupt("Planner must confirm mission analysis before COA development.")
    return {**state, "current_step": "COA_DEVELOPMENT"}


async def coa_development_node(state: PlanningGraphState, coa_designator: str) -> PlanningGraphState:
    """Develop a single COA through agent pipeline."""
    pip = PlanningInitiationPackage.model_validate_json(state["pip_json"])
    analysis = MissionAnalysisOutput.model_validate_json(state["mission_analysis_json"])
    guidance = PlannerGuidance.model_validate_json(state["guidance_json"]) if state.get("guidance_json") else None
    
    # Step 1: Aircraft matching
    aircraft_agent = AircraftMatchingAgent()
    aircraft_result = await aircraft_agent.run(
        AircraftMatchingInput(
            pip=pip,
            mission_analysis=analysis,
            coa_designator=coa_designator
        ),
        guidance
    )
    aircraft_type = aircraft_result.output.selected_aircraft_type
    
    # Step 2: Route planning
    route_agent = RoutePlanningAgent()
    route_result = await route_agent.run(
        RoutePlanningInput(
            pip=pip,
            mission_analysis=analysis,
            aircraft_type=aircraft_type,
            coa_designator=coa_designator
        ),
        guidance
    )
    
    # Step 3: Fuel planning
    fuel_agent = FuelPlanningAgent()
    fuel_result = await fuel_agent.run(
        FuelPlanningInput(
            aircraft_type=aircraft_type,
            payload_lbs=pip.payload.total_weight_lbs,
            legs=route_result.output.legs
        ),
        guidance
    )
    
    # Build COA with all results
    overall_confidence = min(
        aircraft_result.confidence,
        route_result.confidence,
        fuel_result.confidence
    )
    
    # Combine reasoning traces
    combined_trace = AgentReasoningTrace(
        steps=aircraft_result.reasoning_trace.steps +
              route_result.reasoning_trace.steps +
              fuel_result.reasoning_trace.steps
    )
    
    # Update legs with fuel burn values
    legs = route_result.output.legs
    for i, leg in enumerate(legs):
        if i < len(fuel_result.output.fuel_plan_legs):
            fuel_data = fuel_result.output.fuel_plan_legs[i]
            legs[i] = leg.model_copy(update={"fuel_burn_lbs": fuel_data["fuel_burn_lbs"]})
    
    # Time calculations
    on_time = True
    arrival_delta_min = 0.0
    if legs:
        final_leg = legs[-1]
        if final_leg.arrival_time <= pip.timing.required_arrival:
            on_time = True
            arrival_delta_min = (final_leg.arrival_time - pip.timing.required_arrival).total_seconds() / 60
        else:
            on_time = False
            arrival_delta_min = (final_leg.arrival_time - pip.timing.required_arrival).total_seconds() / 60
    
    # Build measures
    measures = COAMeasures(
        mop=MOPMeasures(
            actual_fuel_burn_lbs=fuel_result.output.total_fuel_burn_lbs,
            actual_airspeed_ktas=float(AIRCRAFT_PERF[aircraft_type]["cruise_ktas"]),
            actual_payload_fraction=pip.payload.total_weight_lbs / AIRCRAFT_PERF[aircraft_type]["max_payload_lbs"],
            fuel_stop_durations_min=[90.0] * (len(legs) - 1) if len(legs) > 1 else [],
        ),
        moe=MOEMeasures(
            fuel_stop_achieved=len(route_result.output.fuel_stops) > 0,
            crew_rest_compliant=True,
            all_clearances_obtained=True,
        ),
        mos=MOSMeasures(
            on_time_arrival=on_time,
            arrival_delta_minutes=arrival_delta_min,
            payload_delivered=fuel_result.output.feasible,
            mission_abort=not fuel_result.output.feasible,
            all_pip_constraints_met=True,
            all_pip_restraints_honored=True,
        )
    )
    
    # Create COA
    coa = CourseOfAction(
        id=str(uuid.uuid4()),
        session_id=state["session_id"],
        designator=coa_designator,
        status=COAStatus.DRAFT,
        concept_of_operations=f"Airlift {pip.payload.total_weight_lbs:.0f} lbs from {pip.routing.origin.icao} "
                               f"to {pip.routing.destination.icao} via {aircraft_type}, "
                               f"{'direct' if not route_result.output.fuel_stops else 'with fuel stop at ' + ', '.join(route_result.output.fuel_stops)}.",
        aircraft_type=aircraft_type,
        legs=legs,
        measures=measures,
        agent_reasoning=combined_trace,
    )
    
    # Add to COAs list
    existing_coas = list(state.get("coas_json", []))
    existing_coas.append(coa.model_dump_json())
    
    return {**state, "coas_json": existing_coas}


async def coa_a_node(state: PlanningGraphState) -> PlanningGraphState:
    """Develop COA_A."""
    return await coa_development_node(state, "COA_A")


async def coa_b_node(state: PlanningGraphState) -> PlanningGraphState:
    """Develop COA_B."""
    return await coa_development_node(state, "COA_B")


async def crew_scheduling_node(state: PlanningGraphState) -> PlanningGraphState:
    """Execute crew scheduling analysis for all COAs."""
    pip = PlanningInitiationPackage.model_validate_json(state["pip_json"])
    coas_json = state.get("coas_json", [])
    
    crew_results = []
    for coa_json in coas_json:
        coa = CourseOfAction.model_validate_json(coa_json)
        agent = CrewSchedulingAgent()
        result = await agent.run(CrewSchedulingInput(coa=coa, pip=pip))
        crew_results.append(result.output.model_dump())
    
    return {
        **state,
        "crew_scheduling_results": crew_results,
    }


async def risk_assessment_node(state: PlanningGraphState) -> PlanningGraphState:
    """Execute risk assessment for all COAs."""
    coas_json = state.get("coas_json", [])
    
    risk_results = []
    for coa_json in coas_json:
        coa = CourseOfAction.model_validate_json(coa_json)
        agent = RiskAssessmentAgent()
        result = await agent.run(RiskAssessmentInput(coa=coa))
        risk_results.append(result.output.model_dump())
    
    return {
        **state,
        "risk_assessment_results": risk_results,
    }


async def conflict_detection_node(state: PlanningGraphState) -> PlanningGraphState:
    """Execute conflict detection for all COAs."""
    coas_json = state.get("coas_json", [])
    all_coas = [CourseOfAction.model_validate_json(coa_json) for coa_json in coas_json]
    
    conflict_results = []
    for coa in all_coas:
        agent = ConflictDetectionAgent()
        result = await agent.run(ConflictDetectionInput(coa=coa, all_coas=all_coas))
        conflict_results.append(result.output.model_dump())
    
    return {
        **state,
        "conflict_results": conflict_results,
    }


async def coa_scoring_node(state: PlanningGraphState) -> PlanningGraphState:
    """Execute COA scoring and comparison."""
    coas_json = state.get("coas_json", [])
    analysis = MissionAnalysisOutput.model_validate_json(state["mission_analysis_json"])
    
    coas = [CourseOfAction.model_validate_json(coa_json) for coa_json in coas_json]
    
    agent = COAScoringAgent()
    result = await agent.run(COAScoringInput(
        session_id=state["session_id"],
        coas=coas,
        mission_analysis=analysis
    ))
    
    return {
        **state,
        "coa_comparison_report": result.output.model_dump(),
    }


def build_planning_graph(checkpointer=None):
    """Build the LangGraph planning graph."""
    graph = StateGraph(PlanningGraphState)
    
    graph.add_node("mission_analysis", mission_analysis_node)
    graph.add_node("human_review", human_review_node)
    graph.add_node("coa_a", coa_a_node)
    graph.add_node("coa_b", coa_b_node)
    graph.add_node("crew_scheduling", crew_scheduling_node)
    graph.add_node("risk_assessment", risk_assessment_node)
    graph.add_node("conflict_detection", conflict_detection_node)
    graph.add_node("coa_scoring", coa_scoring_node)
    
    graph.set_entry_point("mission_analysis")
    graph.add_edge("mission_analysis", "human_review")
    graph.add_edge("human_review", "coa_a")
    graph.add_edge("coa_a", "coa_b")
    graph.add_edge("coa_b", "crew_scheduling")
    graph.add_edge("crew_scheduling", "risk_assessment")
    graph.add_edge("risk_assessment", "conflict_detection")
    graph.add_edge("conflict_detection", "coa_scoring")
    graph.add_edge("coa_scoring", END)
    
    return graph.compile(checkpointer=checkpointer, interrupt_before=["human_review"])
