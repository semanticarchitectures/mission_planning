"""Tests for Anomaly Injector."""

import pytest
from test_system.simulator.anomaly_injector import AnomalyInjector, AnomalySpec, AnomalyType
from shared.models import (
    SimulationResult,
    SimulationEvent,
    COAMeasures,
    MOPMeasures,
    MOEMeasures,
    MOSMeasures,
)
from datetime import datetime


@pytest.mark.asyncio
async def test_headwind_increases_flight_hours():
    """Test that headwind anomaly increases flight hours."""
    result = SimulationResult(
        coa_id="test-coa",
        coa_version=1,
        scenario_id="test",
        outcome="SUCCESS",
        events=[],
        measures=COAMeasures(
            mop=MOPMeasures(actual_fuel_burn_lbs=80000.0),
            moe=MOEMeasures(),
            mos=MOSMeasures()
        ),
        anomalies_injected=[],
        pass_result=True
    )
    
    injector = AnomalyInjector()
    anomalies = [AnomalySpec(
        anomaly_type=AnomalyType.HEADWIND,
        leg_index=0,
        magnitude=2.0,
        trigger_at_pct=0.3
    )]
    
    modified = injector.apply(result, anomalies)
    
    assert modified.measures.mop.actual_fuel_burn_lbs > result.measures.mop.actual_fuel_burn_lbs
    assert len(modified.anomalies_injected) == 1
    assert modified.anomalies_injected[0].anomaly_type == "HEADWIND"


@pytest.mark.asyncio
async def test_tailwind_reduces_flight_hours():
    """Test that tailwind anomaly reduces flight hours."""
    result = SimulationResult(
        coa_id="test-coa",
        coa_version=1,
        scenario_id="test",
        outcome="SUCCESS",
        events=[],
        measures=COAMeasures(
            mop=MOPMeasures(actual_fuel_burn_lbs=80000.0),
            moe=MOEMeasures(),
            mos=MOSMeasures()
        ),
        anomalies_injected=[],
        pass_result=True
    )
    
    original_fuel = result.measures.mop.actual_fuel_burn_lbs
    
    injector = AnomalyInjector()
    anomalies = [AnomalySpec(
        anomaly_type=AnomalyType.TAILWIND,
        leg_index=0,
        magnitude=2.0,
        trigger_at_pct=0.2
    )]
    
    modified = injector.apply(result, anomalies)
    
    assert modified.measures.mop.actual_fuel_burn_lbs < original_fuel
    assert len(modified.anomalies_injected) == 1
    assert modified.anomalies_injected[0].anomaly_type == "TAILWIND"


@pytest.mark.asyncio
async def test_fuel_leak_reduces_remaining_fuel():
    """Test that fuel leak anomaly reduces remaining fuel."""
    result = SimulationResult(
        coa_id="test-coa",
        coa_version=1,
        scenario_id="test",
        outcome="SUCCESS",
        events=[],
        measures=COAMeasures(
            mop=MOPMeasures(actual_fuel_burn_lbs=80000.0),
            moe=MOEMeasures(),
            mos=MOSMeasures()
        ),
        anomalies_injected=[],
        pass_result=True
    )
    
    original_fuel = result.measures.mop.actual_fuel_burn_lbs
    
    injector = AnomalyInjector()
    anomalies = [AnomalySpec(
        anomaly_type=AnomalyType.FUEL_LEAK,
        leg_index=0,
        magnitude=3.0,
        trigger_at_pct=0.4
    )]
    
    modified = injector.apply(result, anomalies)
    
    # Fuel leak increases burn (less remaining)
    assert modified.measures.mop.actual_fuel_burn_lbs > original_fuel
    assert len(modified.anomalies_injected) == 1
    assert modified.anomalies_injected[0].anomaly_type == "FUEL_LEAK"


@pytest.mark.asyncio
async def test_engine_degradation_adds_hours_and_anomaly_flag():
    """Test that engine degradation increases flight hours and sets flag."""
    result = SimulationResult(
        coa_id="test-coa",
        coa_version=1,
        scenario_id="test",
        outcome="SUCCESS",
        events=[],
        measures=COAMeasures(
            mop=MOPMeasures(actual_fuel_burn_lbs=80000.0),
            moe=MOEMeasures(contingencies_triggered=[]),
            mos=MOSMeasures()
        ),
        anomalies_injected=[],
        pass_result=True
    )
    
    original_fuel = result.measures.mop.actual_fuel_burn_lbs
    
    injector = AnomalyInjector()
    anomalies = [AnomalySpec(
        anomaly_type=AnomalyType.ENGINE_DEGRADATION,
        leg_index=0,
        magnitude=1.5,
        trigger_at_pct=0.5
    )]
    
    modified = injector.apply(result, anomalies)
    
    assert modified.measures.mop.actual_fuel_burn_lbs > original_fuel
    assert "engine_degradation" in modified.measures.moe.contingencies_triggered
    assert len(modified.anomalies_injected) == 1


@pytest.mark.asyncio
async def test_multiple_anomalies_stack():
    """Test that multiple anomalies apply correctly."""
    result = SimulationResult(
        coa_id="test-coa",
        coa_version=1,
        scenario_id="test",
        outcome="SUCCESS",
        events=[],
        measures=COAMeasures(
            mop=MOPMeasures(actual_fuel_burn_lbs=80000.0),
            moe=MOEMeasures(),
            mos=MOSMeasures()
        ),
        anomalies_injected=[],
        pass_result=True
    )
    
    original_fuel = result.measures.mop.actual_fuel_burn_lbs
    
    injector = AnomalyInjector()
    anomalies = [
        AnomalySpec(
            anomaly_type=AnomalyType.HEADWIND,
            leg_index=0,
            magnitude=1.5,
            trigger_at_pct=0.25
        ),
        AnomalySpec(
            anomaly_type=AnomalyType.ENGINE_DEGRADATION,
            leg_index=0,
            magnitude=1.0,
            trigger_at_pct=0.6
        )
    ]
    
    modified = injector.apply(result, anomalies)
    
    # Both anomalies should increase fuel burn
    assert modified.measures.mop.actual_fuel_burn_lbs > original_fuel
    assert len(modified.anomalies_injected) == 2
