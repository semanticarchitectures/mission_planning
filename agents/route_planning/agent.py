"""Route Planning Agent - generates mission legs."""

from datetime import timedelta
from typing import Optional
from pydantic import BaseModel
from agents.base import PlanningAgentBase, AgentResult
from agents.physics import haversine_nm, max_range_nm, AIRPORT_COORDS, AIRCRAFT_PERF
from shared.models import (
    PlanningInitiationPackage,
    MissionAnalysisOutput,
    MissionLeg,
    PlannerGuidance,
    AgentReasoningTrace,
)


class RoutePlanningInput(BaseModel):
    """Input for route planning agent."""
    pip: PlanningInitiationPackage
    mission_analysis: MissionAnalysisOutput
    aircraft_type: str
    coa_designator: str


class RoutePlanningOutput(BaseModel):
    """Output from route planning agent."""
    legs: list[MissionLeg]
    route_type: str  # "direct" | "fuel_stop"
    fuel_stops: list[str]
    total_distance_nm: float


class RoutePlanningAgent(PlanningAgentBase):
    """Agent for route planning: generates mission legs with fuel stops as needed."""
    
    agent_id = "route_planning_v1"
    version = "0.1.0"
    
    async def run(
        self, 
        context: RoutePlanningInput, 
        guidance: Optional[PlannerGuidance] = None
    ) -> AgentResult[RoutePlanningOutput]:
        """Generate mission legs for the given aircraft and routing."""
        
        origin = context.pip.routing.origin.icao
        destination = context.pip.routing.destination.icao
        payload_lbs = context.pip.payload.total_weight_lbs
        aircraft_type = context.aircraft_type
        
        # Calculate direct distance
        if origin in AIRPORT_COORDS and destination in AIRPORT_COORDS:
            lat1, lon1 = AIRPORT_COORDS[origin]
            lat2, lon2 = AIRPORT_COORDS[destination]
            direct_dist = haversine_nm(lat1, lon1, lat2, lon2)
        else:
            direct_dist = context.pip.routing.distance_nm
        
        max_range = max_range_nm(aircraft_type, payload_lbs)
        
        # Determine if direct flight is feasible
        if direct_dist <= max_range * 0.95:  # 5% safety margin
            legs = [self._build_leg(
                1, origin, destination, direct_dist,
                aircraft_type, payload_lbs, context.pip.timing.earliest_departure
            )]
            route_type = "direct"
            fuel_stops = []
        else:
            # Need fuel stop(s)
            best_stop = self._find_best_fuel_stop(origin, destination, direct_dist, aircraft_type, payload_lbs)
            
            if best_stop in AIRPORT_COORDS and origin in AIRPORT_COORDS and destination in AIRPORT_COORDS:
                leg1_dist = haversine_nm(*AIRPORT_COORDS[origin], *AIRPORT_COORDS[best_stop])
                leg2_dist = haversine_nm(*AIRPORT_COORDS[best_stop], *AIRPORT_COORDS[destination])
            else:
                leg1_dist = direct_dist / 2
                leg2_dist = direct_dist / 2
            
            dep_time_1 = context.pip.timing.earliest_departure
            arr_time_1 = dep_time_1 + timedelta(hours=leg1_dist / AIRCRAFT_PERF[aircraft_type]["cruise_ktas"])
            ground_time = timedelta(hours=1.5)
            dep_time_2 = arr_time_1 + ground_time
            arr_time_2 = dep_time_2 + timedelta(hours=leg2_dist / AIRCRAFT_PERF[aircraft_type]["cruise_ktas"])
            
            legs = [
                self._build_leg(1, origin, best_stop, leg1_dist, aircraft_type, payload_lbs, dep_time_1, arr_time_1),
                self._build_leg(2, best_stop, destination, leg2_dist, aircraft_type, payload_lbs, dep_time_2, arr_time_2),
            ]
            route_type = "fuel_stop"
            fuel_stops = [best_stop]
        
        confidence = 0.90 if route_type == "direct" else 0.85
        
        sat_entry = self._make_sat_entry(
            agent_id=self.agent_id,
            action="route_planning",
            interpretation=f"Route type: {route_type}. {len(legs)} legs. Fuel stops: {', '.join(fuel_stops) if fuel_stops else 'none'}",
            constraints_binding=[c.id for c in context.pip.constraints],
            alternatives=[],
            selected_option_id=route_type,
            selection_rationale=f"Selected {route_type} routing based on aircraft range ({max_range:.0f} nm) vs. distance ({direct_dist:.0f} nm).",
            projected_outcome=f"Route with {len(legs)} legs generated successfully.",
            confidence=confidence,
            risk_flags=[],
        )
        
        output = RoutePlanningOutput(
            legs=legs,
            route_type=route_type,
            fuel_stops=fuel_stops,
            total_distance_nm=direct_dist
        )
        return AgentResult(
            output=output,
            confidence=confidence,
            reasoning_trace=AgentReasoningTrace(steps=[sat_entry])
        )
    
    def _find_best_fuel_stop(
        self, 
        origin: str, 
        dest: str, 
        total_dist: float, 
        aircraft_type: str, 
        payload_lbs: float
    ) -> str:
        """Find optimal intermediate fuel stop minimizing total distance."""
        max_r = max_range_nm(aircraft_type, payload_lbs)
        candidates = []
        
        for icao, (lat, lon) in AIRPORT_COORDS.items():
            if icao in (origin, dest):
                continue
            if origin not in AIRPORT_COORDS or dest not in AIRPORT_COORDS:
                continue
            
            d1 = haversine_nm(*AIRPORT_COORDS[origin], lat, lon)
            d2 = haversine_nm(lat, lon, *AIRPORT_COORDS[dest])
            
            if d1 < max_r * 0.95 and d2 < max_r * 0.95:
                candidates.append((icao, d1 + d2))
        
        if candidates:
            return min(candidates, key=lambda x: x[1])[0]
        return "LPLA"  # fallback to Azores
    
    def _build_leg(
        self, 
        num: int, 
        dep_icao: str, 
        arr_icao: str, 
        dist_nm: float, 
        aircraft_type: str, 
        payload_lbs: float, 
        dep_time,
        arr_time=None
    ) -> MissionLeg:
        """Build a single mission leg with physics-based fuel burn."""
        from agents.physics import fuel_burn_per_nm
        
        perf = AIRCRAFT_PERF[aircraft_type]
        if arr_time is None:
            flight_hours = dist_nm / perf["cruise_ktas"]
            arr_time = dep_time + timedelta(hours=flight_hours)
        
        gross_weight = perf["oew_lbs"] + payload_lbs + perf["max_fuel_lbs"]
        burn_per_nm = fuel_burn_per_nm(aircraft_type, gross_weight)
        fuel_burn = burn_per_nm * dist_nm
        
        return MissionLeg(
            leg_number=num,
            departure_icao=dep_icao,
            arrival_icao=arr_icao,
            departure_time=dep_time,
            arrival_time=arr_time,
            altitude_ft=37000,
            airspeed_ktas=perf["cruise_ktas"],
            distance_nm=dist_nm,
            fuel_burn_lbs=fuel_burn,
        )
