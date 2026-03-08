"""Simulator anomaly injection framework."""

from enum import Enum
from pydantic import BaseModel
from datetime import timedelta
from shared.models import SimulationResult, AnomalyRecord, SimulationEvent
from typing import Union


class AnomalyType(str, Enum):
    """Types of anomalies that can be injected into simulation."""
    HEADWIND = "HEADWIND"
    TAILWIND = "TAILWIND"
    FUEL_LEAK = "FUEL_LEAK"
    ENGINE_DEGRADATION = "ENGINE_DEGRADATION"
    WEATHER_DIVERT = "WEATHER_DIVERT"
    GROUND_DELAY = "GROUND_DELAY"
    PAYLOAD_OFFLOAD = "PAYLOAD_OFFLOAD"


class AnomalySpec(BaseModel):
    """Specification for injecting an anomaly."""
    anomaly_type: AnomalyType
    leg_index: int = 0
    magnitude: float = 1.0
    trigger_at_pct: float = 0.5


class AnomalyInjector:
    """Apply anomalies to simulation results."""
    
    def apply(self, sim_result: SimulationResult, anomalies: list[Union[AnomalySpec, dict]]) -> SimulationResult:
        """Apply anomalies to a simulation result, returning modified result."""
        if not anomalies:
            return sim_result
        
        # Make a copy to avoid modifying the original
        result = sim_result.model_copy(deep=True)
        
        for anomaly_spec in anomalies:
            # Convert dict to AnomalySpec if needed
            if isinstance(anomaly_spec, dict):
                # Handle different naming conventions
                anom_type = anomaly_spec.get("anomaly_type") or anomaly_spec.get("type")
                if isinstance(anom_type, str):
                    anom_type = anom_type.upper()
                anomaly_spec = AnomalySpec(
                    anomaly_type=anom_type,
                    leg_index=anomaly_spec.get("leg_index", anomaly_spec.get("leg", 0)),
                    magnitude=anomaly_spec.get("magnitude", 1.0),
                    trigger_at_pct=anomaly_spec.get("trigger_at_pct", 0.5)
                )
            
            result = self._apply_single_anomaly(result, anomaly_spec)
        
        return result
    
    def _apply_single_anomaly(self, result: SimulationResult, anomaly: AnomalySpec) -> SimulationResult:
        """Apply a single anomaly to the result."""
        anom_type = anomaly.anomaly_type
        magnitude = anomaly.magnitude
        leg_index = anomaly.leg_index
        
        if anom_type == AnomalyType.HEADWIND:
            # 15% per unit magnitude
            time_multiplier = 1.0 + (magnitude * 0.15)
            old_flight_hours = (result.measures.mop.actual_fuel_burn_lbs or 0) / 100.0
            result.measures.mop.actual_fuel_burn_lbs = (result.measures.mop.actual_fuel_burn_lbs or 0) * time_multiplier
            result.anomalies_injected.append(AnomalyRecord(
                anomaly_type="HEADWIND",
                description=f"Headwind of magnitude {magnitude} applied to leg {leg_index}",
                injected_at_leg=leg_index,
                severity="MEDIUM"
            ))
        
        elif anom_type == AnomalyType.TAILWIND:
            # 10% per unit (max reduction to 0.7x)
            time_multiplier = max(0.7, 1.0 - (magnitude * 0.10))
            result.measures.mop.actual_fuel_burn_lbs = (result.measures.mop.actual_fuel_burn_lbs or 0) * time_multiplier
            result.anomalies_injected.append(AnomalyRecord(
                anomaly_type="TAILWIND",
                description=f"Tailwind of magnitude {magnitude} applied to leg {leg_index}",
                injected_at_leg=leg_index,
                severity="LOW"
            ))
        
        elif anom_type == AnomalyType.FUEL_LEAK:
            # Reduce fuel remaining by magnitude * 5000 lbs
            fuel_lost = magnitude * 5000
            if result.measures.mop.actual_fuel_burn_lbs:
                result.measures.mop.actual_fuel_burn_lbs += fuel_lost
            result.anomalies_injected.append(AnomalyRecord(
                anomaly_type="FUEL_LEAK",
                description=f"Fuel leak of {fuel_lost:.0f} lbs on leg {leg_index}",
                injected_at_leg=leg_index,
                severity="HIGH"
            ))
        
        elif anom_type == AnomalyType.ENGINE_DEGRADATION:
            # 8% per unit magnitude flight hours increase
            time_multiplier = 1.0 + (magnitude * 0.08)
            result.measures.mop.actual_fuel_burn_lbs = (result.measures.mop.actual_fuel_burn_lbs or 0) * time_multiplier
            result.measures.moe.contingencies_triggered.append("engine_degradation")
            result.anomalies_injected.append(AnomalyRecord(
                anomaly_type="ENGINE_DEGRADATION",
                description=f"Engine degradation of magnitude {magnitude} on leg {leg_index}",
                injected_at_leg=leg_index,
                severity="HIGH"
            ))
        
        elif anom_type == AnomalyType.WEATHER_DIVERT:
            # Add 2.5 * magnitude hours to flight time
            hours_added = 2.5 * magnitude
            if result.measures.mop.actual_fuel_burn_lbs:
                # Approximate: 1 hour of flight roughly 100 lbs fuel
                result.measures.mop.actual_fuel_burn_lbs += hours_added * 100
            result.anomalies_injected.append(AnomalyRecord(
                anomaly_type="WEATHER_DIVERT",
                description=f"Weather divert adding {hours_added:.1f} hours on leg {leg_index}",
                injected_at_leg=leg_index,
                severity="MEDIUM"
            ))
            # Add event
            result.events.append(SimulationEvent(
                timestamp=result.simulated_at,
                event_type="DIVERT",
                description=f"Weather forced divert on leg {leg_index}",
                leg_number=leg_index
            ))
        
        elif anom_type == AnomalyType.GROUND_DELAY:
            # Add magnitude hours to flight time
            hours_added = magnitude
            if result.measures.mop.actual_fuel_burn_lbs:
                result.measures.mop.actual_fuel_burn_lbs += hours_added * 100
            result.anomalies_injected.append(AnomalyRecord(
                anomaly_type="GROUND_DELAY",
                description=f"Ground delay of {hours_added:.1f} hours at leg {leg_index}",
                injected_at_leg=leg_index,
                severity="MEDIUM"
            ))
            result.events.append(SimulationEvent(
                timestamp=result.simulated_at,
                event_type="GROUND_DELAY",
                description=f"Ground delay of {hours_added:.1f} hours",
                leg_number=leg_index
            ))
        
        elif anom_type == AnomalyType.PAYLOAD_OFFLOAD:
            # Reduce payload delivered by magnitude * 1000 lbs
            payload_lost = magnitude * 1000
            current_payload = result.measures.mop.actual_payload_fraction or 0.0
            if current_payload > 0:
                # Approximate payload in lbs (this is a simplified approach)
                result.measures.mop.actual_payload_fraction = max(0.0, current_payload - (payload_lost / 100000.0))
            result.anomalies_injected.append(AnomalyRecord(
                anomaly_type="PAYLOAD_OFFLOAD",
                description=f"Payload offload of {payload_lost:.0f} lbs on leg {leg_index}",
                injected_at_leg=leg_index,
                severity="MEDIUM"
            ))
        
        return result
