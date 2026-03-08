"""Stub simulator for testing COAs."""

from datetime import datetime
from uuid import uuid4
from shared.models import (
    CourseOfAction,
    SimulationResult,
    SimulationEvent,
    COAMeasures,
    MOPMeasures,
    MOEMeasures,
    MOSMeasures,
)


class StubSimulator:
    """Stub simulator that returns deterministic results."""

    def simulate(self, coa: CourseOfAction, scenario_id: str) -> SimulationResult:
        """
        Simulate a COA and return a SimulationResult.

        Args:
            coa: CourseOfAction to simulate
            scenario_id: Scenario identifier

        Returns:
            SimulationResult with stub outcomes
        """
        # Determine outcome based on legs
        outcome = "SUCCESS" if coa.legs else "FAILURE"

        # Calculate fuel burn from legs
        actual_fuel_burn = sum(leg.fuel_burn_lbs for leg in coa.legs) if coa.legs else 50000.0

        # Create events
        events = []
        if coa.legs:
            # Departure event
            events.append(
                SimulationEvent(
                    event_id=str(uuid4()),
                    timestamp=coa.legs[0].departure_time,
                    event_type="DEPARTURE",
                    description=f"Aircraft departed from {coa.legs[0].departure_icao}",
                    leg_number=1,
                )
            )

            # Arrival event
            last_leg = coa.legs[-1]
            events.append(
                SimulationEvent(
                    event_id=str(uuid4()),
                    timestamp=last_leg.arrival_time,
                    event_type="ARRIVAL",
                    description=f"Aircraft arrived at {last_leg.arrival_icao}",
                    leg_number=len(coa.legs),
                )
            )

        # Create measures
        measures = COAMeasures(
            mop=MOPMeasures(
                actual_fuel_burn_lbs=actual_fuel_burn,
                actual_airspeed_ktas=None,
                actual_payload_fraction=None,
                fuel_stop_durations_min=[],
            ),
            moe=MOEMeasures(
                fuel_stop_achieved=len(coa.legs) > 1,
                crew_rest_compliant=True,
                all_clearances_obtained=True,
                contingencies_triggered=[],
                moe_scores={},
            ),
            mos=MOSMeasures(
                on_time_arrival=True,
                arrival_delta_minutes=0.0,
                payload_delivered=True,
                mission_abort=False,
                all_pip_constraints_met=True,
                all_pip_restraints_honored=True,
            ),
        )

        return SimulationResult(
            coa_id=coa.id,
            coa_version=coa.version,
            run_id=str(uuid4()),
            scenario_id=scenario_id,
            outcome=outcome,
            events=events,
            measures=measures,
            anomalies_injected=[],
            pass_result=(outcome == "SUCCESS"),
            failures=[],
            simulated_at=datetime.utcnow(),
        )
