# MEG Run Matrix Coverage Report

**Generated:** 2026-03-08 11:58Z
**Total scenarios:** 30

## Coverage Matrix

**Coverage:** 23/96 cells (24.0%)

### Approach × Atmospheric Conditions

| Approach \ Atmospheric | standard | adverse_headwind | adverse_weather | favorable_tailwind |
|---|---|---|---|---|
| direct_routing | SCN-007, SCN-010, SCN-020, SCN-012, SCN-015, SCN-019, SCN-024, SCN-029 | SCN-006, SCN-014 | SCN-008, SCN-017, SCN-025 | SCN-013, SCN-027, SCN-022 |
| fuel_stop_routing | SCN-009, SCN-011, SCN-021, SCN-026 | SCN-018, SCN-028, SCN-023 | SCN-030 | SCN-016 |

### Asset Availability × Clearance Status

| Asset \ Clearance | pre_cleared | partial_clearance | denied |
|---|---|---|---|
| full | SCN-006, SCN-008, SCN-010, SCN-020, SCN-013, SCN-027, SCN-018, SCN-028 | SCN-011, SCN-017 | SCN-012, SCN-021 |
| c17_only | SCN-016, SCN-025 | — | — |
| c5_only | SCN-015, SCN-022 | SCN-019 | SCN-029 |
| degraded_asset | SCN-007, SCN-009, SCN-014, SCN-023, SCN-030 | SCN-024, SCN-026 | — |

## Scenario Inventory

| ID | Name | Approach | Atmospheric | Assets | Clearance | Success |
|---|---|---|---|---|---|---|
| SCN-001 | — | — | — | — | — | ✓ |
| SCN-002 | — | — | — | — | — | ✓ |
| SCN-003 | — | — | — | — | — | ✓ |
| SCN-004 | — | — | — | — | — | ✓ |
| SCN-005 | — | — | — | — | — | ✓ |
| SCN-006 | Transatlantic Standard with Severe Headwind | direct_routing | adverse_headwind | full | pre_cleared | ✓ |
| SCN-007 | C-5 Engine Degradation Mid-Atlantic | direct_routing | standard | degraded_asset | pre_cleared | ✓ |
| SCN-008 | Weather Divert at Destination | direct_routing | adverse_weather | full | pre_cleared | ✓ |
| SCN-009 | Fuel System Anomaly - C17 Fuel Stop Route | fuel_stop_routing | standard | degraded_asset | pre_cleared | ✓ |
| SCN-010 | Ground Delay - ATC Hold at KDOV | direct_routing | standard | full | pre_cleared | ✓ |
| SCN-011 | Partial Payload Offload - Customs Hold | fuel_stop_routing | standard | full | partial_clearance | ✓ |
| SCN-012 | Clearance Denied - Mission Abort | direct_routing | standard | full | denied | ✗ |
| SCN-013 | Strong Tailwind - Expedited Delivery | direct_routing | favorable_tailwind | full | pre_cleared | ✓ |
| SCN-014 | Combined Anomaly - Headwind and Engine Degradation | direct_routing | adverse_headwind | degraded_asset | pre_cleared | ✓ |
| SCN-015 | Light Cargo Express - C5 High Priority | direct_routing | standard | c5_only | pre_cleared | ✓ |
| SCN-016 | C17 Fuel Stop with Tailwind Assist | fuel_stop_routing | favorable_tailwind | c17_only | pre_cleared | ✓ |
| SCN-017 | Adverse Weather with Partial Clearance | direct_routing | adverse_weather | full | partial_clearance | ✓ |
| SCN-018 | C17 Fuel Stop with Headwind and Fuel Leak | fuel_stop_routing | adverse_headwind | full | pre_cleared | ✓ |
| SCN-019 | C5 Direct with Partial Clearance Delay | direct_routing | standard | c5_only | partial_clearance | ✓ |
| SCN-020 | Maximum Payload Stress Test - C5 | direct_routing | standard | full | pre_cleared | ✓ |
| SCN-021 | Fuel Stop Route - Clearance Denied at Departure | fuel_stop_routing | standard | full | denied | ✗ |
| SCN-022 | C5 Direct Express with Strong Tailwind | direct_routing | favorable_tailwind | c5_only | pre_cleared | ✓ |
| SCN-023 | C17 Fuel Stop - Headwind with Degraded Aircraft | fuel_stop_routing | adverse_headwind | degraded_asset | pre_cleared | ✓ |
| SCN-024 | Degraded Asset with Partial Clearance | direct_routing | standard | degraded_asset | partial_clearance | ✓ |
| SCN-025 | C17 Direct - Adverse Weather Divert | direct_routing | adverse_weather | c17_only | pre_cleared | ✓ |
| SCN-026 | Fuel Stop with Degraded Asset and Partial Clearance | fuel_stop_routing | standard | degraded_asset | partial_clearance | ✓ |
| SCN-027 | Light Cargo Express - Maximum Tailwind | direct_routing | favorable_tailwind | full | pre_cleared | ✓ |
| SCN-028 | Worst Case - Headwind Plus Ground Delay on Fuel Stop Route | fuel_stop_routing | adverse_headwind | full | pre_cleared | ✓ |
| SCN-029 | C5 Clearance Denied | direct_routing | standard | c5_only | denied | ✗ |
| SCN-030 | Maximum Stress - Weather Divert and Engine Degradation | fuel_stop_routing | adverse_weather | degraded_asset | pre_cleared | ✓ |

## Gaps Identified

74 uncovered cells:
- direct_routing × standard × full × partial_clearance
- direct_routing × standard × c17_only × pre_cleared
- direct_routing × standard × c17_only × partial_clearance
- direct_routing × standard × c17_only × denied
- direct_routing × standard × degraded_asset × denied
- direct_routing × adverse_headwind × full × partial_clearance
- direct_routing × adverse_headwind × full × denied
- direct_routing × adverse_headwind × c17_only × pre_cleared
- direct_routing × adverse_headwind × c17_only × partial_clearance
- direct_routing × adverse_headwind × c17_only × denied
- direct_routing × adverse_headwind × c5_only × pre_cleared
- direct_routing × adverse_headwind × c5_only × partial_clearance
- direct_routing × adverse_headwind × c5_only × denied
- direct_routing × adverse_headwind × degraded_asset × partial_clearance
- direct_routing × adverse_headwind × degraded_asset × denied
- direct_routing × adverse_weather × full × denied
- direct_routing × adverse_weather × c17_only × partial_clearance
- direct_routing × adverse_weather × c17_only × denied
- direct_routing × adverse_weather × c5_only × pre_cleared
- direct_routing × adverse_weather × c5_only × partial_clearance
  _(+54 more)_