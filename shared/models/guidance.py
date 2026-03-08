"""Planner guidance model for controlling agent behavior."""

from pydantic import BaseModel, Field
from typing import Optional


class PlannerGuidance(BaseModel):
    """Planner-provided guidance for mission planning agents."""
    
    prefer_fewer_fuel_stops: bool = False
    prioritize_speed: bool = False
    prioritize_fuel_efficiency: bool = False
    preferred_aircraft_type: Optional[str] = None
    avoid_countries: list[str] = Field(default_factory=list)
    max_crew_duty_hours: Optional[float] = None
    notes: str = ""
