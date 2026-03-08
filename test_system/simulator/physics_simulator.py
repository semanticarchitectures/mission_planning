"""Physics-based MOP-level simulator."""

import uuid
from datetime import datetime
from agents.physics import fuel_burn_per_nm, AIRCRAFT_PERF
from test_system.simulator.anomaly_injector import AnomalyInjector, AnomalySpec
from shared.models import (
    CourseOfAction,
    SimulationResult,
    SimulationEvent,
    COAMeasures,
    MOPMeasures,
    MOEMeasures,
    MOSMeasures,
    TestFailure,
)


class PhysicsSimulator:
    """MOP-level physics simulation using AIRCRAFT_PERF tables."""
    
    def simulate(
        self,
        coa: CourseOfAction,
        scenario_id: str,
        anomalies: list[AnomalySpec] = None,
        clearance_status: str = "pre_cleared",
    ) -> SimulationResult:
        """Simulate COA execution and return SimulationResult with MOS/MOE/MOP."""
        anomalies = anomalies or []
        events = []

        # Clearance denied: immediate abort
        if clearance_status == "denied":
            return SimulationResult(
                coa_id=coa.id,
                coa_version=coa.version,
                scenario_id=scenario_id,
                outcome="FAILURE",
                events=[SimulationEvent(
                    timestamp=coa.legs[0].departure_time if coa.legs else __import__("datetime").datetime.utcnow(),
                    event_type="ABORT",
                    description="Mission aborted: airspace clearance denied",
                    leg_number=None,
                )],
                measures=COAMeasures(
                    mop=MOPMeasures(actual_fuel_burn_lbs=0.0, actual_airspeed_ktas=0.0, actual_payload_fraction=0.0),
                    moe=MOEMeasures(all_clearances_obtained=False),
                    mos=MOSMeasures(payload_delivered=False, mission_abort=True),
                ),
                anomalies_injected=[],
                pass_result=False,
                failures=[TestFailure(
                    criterion="clearance",
                    expected="clearance_granted",
                    actual="clearance_denied",
                    message="Mission aborted: airspace clearance was denied",
                )],
            )

        # Validate COA
        if not coa.legs or not coa.aircraft_type:
            return SimulationResult(
                coa_id=coa.id,
                coa_version=coa.version,
                scenario_id=scenario_id,
                outcome="FAILURE",
                events=[],
                measures=COAMeasures(),
                anomalies_injected=[],
                pass_result=False,
                failures=[TestFailure(
                    failure_id=str(uuid.uuid4()),
                    criterion="feasibility",
                    expected="valid COA with legs and aircraft_type",
                    actual="missing legs or aircraft_type",
                    message="COA not fully specified"
                )]
            )
        
        aircraft_type = coa.aircraft_type
        # Extract payload from measures if available
        payload_lbs = (coa.measures.mop.actual_payload_fraction or 0.5) * AIRCRAFT_PERF[aircraft_type]["max_payload_lbs"]
        
        total_fuel_burn = 0.0
        current_fuel = AIRCRAFT_PERF[aircraft_type]["max_fuel_lbs"]
        mission_abort = False
        
        for leg in coa.legs:
            events.append(SimulationEvent(
                timestamp=leg.departure_time,
                event_type="DEPARTURE",
                description=f"Departed {leg.departure_icao}",
                leg_number=leg.leg_number,
            ))
            
            gross_weight = AIRCRAFT_PERF[aircraft_type]["oew_lbs"] + payload_lbs + current_fuel
            burn_per_nm = fuel_burn_per_nm(aircraft_type, gross_weight)
            
            # Apply weather anomaly if present for this leg
            # Supports both legacy dict anomalies and AnomalySpec objects.
            weather_factor = 1.0
            for anomaly in anomalies:
                if isinstance(anomaly, dict):
                    anom_type = str(anomaly.get("type", "")).lower()
                    anom_leg = anomaly.get("leg", 0)
                else:
                    anom_type_val = anomaly.anomaly_type
                    anom_type = (anom_type_val.value if hasattr(anom_type_val, "value") else str(anom_type_val)).lower()
                    anom_leg = anomaly.leg_index
                if anom_type == "headwind" and anom_leg == leg.leg_number:
                    weather_factor = 1.10  # 10% fuel penalty for headwind
            
            actual_burn = burn_per_nm * leg.distance_nm * weather_factor
            total_fuel_burn += actual_burn
            current_fuel -= actual_burn
            
            if current_fuel < AIRCRAFT_PERF[aircraft_type]["reserve_fuel_lbs"]:
                mission_abort = True
                events.append(SimulationEvent(
                    timestamp=leg.arrival_time,
                    event_type="ABORT",
                    description=f"Mission abort: fuel below reserves on leg {leg.leg_number}",
                    leg_number=leg.leg_number,
                ))
                break
            
            # Refuel at intermediate stops
            if leg.leg_number < len(coa.legs):
                events.append(SimulationEvent(
                    timestamp=leg.arrival_time,
                    event_type="FUEL_STOP",
                    description=f"Fuel stop at {leg.arrival_icao}: refueled to max",
                    leg_number=leg.leg_number,
                ))
                current_fuel = AIRCRAFT_PERF[aircraft_type]["max_fuel_lbs"]
            else:
                events.append(SimulationEvent(
                    timestamp=leg.arrival_time,
                    event_type="ARRIVAL",
                    description=f"Arrived {leg.arrival_icao}, fuel remaining: {current_fuel:.0f} lbs",
                    leg_number=leg.leg_number,
                ))
        
        outcome = "FAILURE" if mission_abort else "SUCCESS"
        
        mop = MOPMeasures(
            actual_fuel_burn_lbs=total_fuel_burn,
            actual_airspeed_ktas=float(AIRCRAFT_PERF[aircraft_type]["cruise_ktas"]),
            actual_payload_fraction=payload_lbs / AIRCRAFT_PERF[aircraft_type]["max_payload_lbs"],
            fuel_stop_durations_min=[90.0] * (len(coa.legs) - 1) if len(coa.legs) > 1 else [],
        )
        
        on_time = not mission_abort
        arrival_delta_min = 0.0
        
        moe = MOEMeasures(
            fuel_stop_achieved=len(coa.legs) > 1,
            crew_rest_compliant=True,
            all_clearances_obtained=True,
            moe_scores={
                "fuel_management": min(100.0, (current_fuel / AIRCRAFT_PERF[aircraft_type]["reserve_fuel_lbs"]) * 100) if not mission_abort else 0.0,
                "timing": 90.0 if on_time else 50.0,
            }
        )
        
        mos = MOSMeasures(
            on_time_arrival=on_time,
            arrival_delta_minutes=arrival_delta_min,
            payload_delivered=not mission_abort,
            mission_abort=mission_abort,
            all_pip_constraints_met=not mission_abort,
            all_pip_restraints_honored=True,
        )
        
        measures = COAMeasures(mop=mop, moe=moe, mos=mos)
        
        pass_result = not mission_abort and on_time
        
        failures = []
        if not pass_result:
            if mission_abort:
                failures.append(TestFailure(
                    failure_id=str(uuid.uuid4()),
                    criterion="mission_success",
                    expected=True,
                    actual=False,
                    message="Mission aborted due to fuel deficit"
                ))
            if not on_time:
                failures.append(TestFailure(
                    failure_id=str(uuid.uuid4()),
                    criterion="on_time_arrival",
                    expected=True,
                    actual=False,
                    message="Late arrival"
                ))
        
        result = SimulationResult(
            coa_id=coa.id,
            coa_version=coa.version,
            scenario_id=scenario_id,
            outcome=outcome,
            events=events,
            measures=measures,
            anomalies_injected=[],
            pass_result=pass_result,
            failures=failures
        )
        
        # Apply anomalies
        if anomalies:
            injector = AnomalyInjector()
            result = injector.apply(result, anomalies)
        
        return result
