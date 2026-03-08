"""Generate Operation Orders from approved COAs."""

from datetime import datetime
from shared.models import CourseOfAction, PlanningInitiationPackage
from shared.models.opord import (
    OperationOrder, OPORDSituation, OPORDExecution,
    OPORDSustainment, OPORDCommandSignal
)


class OPORDGenerator:
    """Generates a 5-paragraph OPORD from an approved COA and PIP."""

    def generate(
        self,
        session_id: str,
        coa: CourseOfAction,
        pip: PlanningInitiationPackage,
        classification: str = "UNCLASSIFIED",
    ) -> OperationOrder:
        """Generate a complete 5-paragraph OPORD from COA and PIP.
        
        Args:
            session_id: The planning session ID
            coa: The selected Course of Action
            pip: The Planning Initiation Package
            classification: Security classification (default UNCLASSIFIED)
            
        Returns:
            A complete OperationOrder object
        """
        # Format DTG: DDHHMM Z Mon YY e.g. "081200ZMAR26"
        now = datetime.utcnow()
        dtg = now.strftime("%d%H%MZ%b%y").upper()

        # Paragraph 2: Mission statement
        aircraft_str = coa.aircraft_type if hasattr(coa, 'aircraft_type') and coa.aircraft_type else "Aircraft"
        payload_weight = pip.payload.total_weight_lbs if hasattr(pip, 'payload') else 0
        origin = pip.routing.origin.icao if hasattr(pip, 'routing') and pip.routing else "KDOV"
        destination = pip.routing.destination.icao if hasattr(pip, 'routing') and pip.routing else "LICZ"
        req_arrival = pip.timing.required_arrival if hasattr(pip, 'timing') else None
        
        req_arrival_str = req_arrival.strftime('%d%H%MZ%b%y').upper() if req_arrival else "NLT specified DTG"
        
        # Get cargo description from first cargo item
        cargo_desc = "cargo"
        if hasattr(pip, 'payload') and pip.payload.cargo_items:
            cargo_desc = pip.payload.cargo_items[0].description
        
        mission_type = "support operational requirements"
        if hasattr(pip, 'hq_guidance') and hasattr(pip.hq_guidance, 'mission_type'):
            mission_type = pip.hq_guidance.mission_type
        
        paragraph_2 = (
            f"{aircraft_str} airlifts {payload_weight:.0f} lbs of "
            f"{cargo_desc} from {origin} to {destination} "
            f"NLT {req_arrival_str} in order to {mission_type}."
        )

        # Paragraph 3: Execution
        leg_summaries = []
        total_distance = 0.0
        total_fuel = 0.0
        total_duration = 0.0
        
        for leg in coa.legs:
            dist = leg.distance_nm
            duration = (leg.arrival_time - leg.departure_time).total_seconds() / 3600.0
            leg_summaries.append(
                f"{leg.departure_icao}→{leg.arrival_icao}: {dist:.0f}nm, {duration:.1f}h"
            )
            total_distance += dist
            total_fuel += leg.fuel_burn_lbs
            total_duration += duration

        fuel_stops = [leg.arrival_icao for leg in coa.legs[:-1]] if len(coa.legs) > 1 else []

        paragraph_3_exec = OPORDExecution(
            concept_of_operations=coa.concept_of_operations or "Standard airlift operations",
            aircraft_type=aircraft_str,
            number_of_legs=len(coa.legs),
            leg_summaries=leg_summaries,
            total_distance_nm=total_distance,
            total_fuel_lbs=total_fuel,
            mission_duration_hours=total_duration,
            special_instructions=[],
        )

        # Paragraph 4: Sustainment
        paragraph_4_sust = OPORDSustainment(
            cargo_description=cargo_desc,
            cargo_weight_lbs=payload_weight,
            fuel_required_lbs=total_fuel,
            fuel_stops=fuel_stops,
            ground_time_per_stop_min=90.0,
        )

        # Build the complete OPORD
        opord = OperationOrder(
            session_id=session_id,
            coa_id=coa.id,
            classification=classification,
            dtg=dtg,
            issuing_unit="AMC Planning Cell",
            references=[],
            paragraph_1_situation=OPORDSituation(),
            paragraph_2_mission=paragraph_2,
            paragraph_3_execution=paragraph_3_exec,
            paragraph_4_sustainment=paragraph_4_sust,
            paragraph_5_command_signal=OPORDCommandSignal(),
            generating_agent="opord_generator_v1",
        )

        return opord
