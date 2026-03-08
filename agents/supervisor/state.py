"""LangGraph state definition for planning graph."""

from typing import TypedDict, Optional, Annotated
from langgraph.graph.message import add_messages


class PlanningGraphState(TypedDict):
    """State passed through the planning graph."""
    session_id: str
    pip_json: str
    mission_analysis_json: Optional[str]
    coas_json: list[str]
    crew_scheduling_results: list[dict]
    risk_assessment_results: list[dict]
    conflict_results: list[dict]
    coa_comparison_report: Optional[dict]
    guidance_json: Optional[str]
    current_step: str
    error: Optional[str]
    messages: Annotated[list, add_messages]
