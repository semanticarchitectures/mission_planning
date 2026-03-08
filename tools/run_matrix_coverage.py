#!/usr/bin/env python3
"""
Generate MEG run matrix coverage report.

Usage: python tools/run_matrix_coverage.py
Outputs: docs/run_matrix_coverage.md
"""
import yaml
from pathlib import Path
from collections import defaultdict
from datetime import datetime

SCENARIO_DIR = Path("fixtures/scenarios")
OUTPUT_FILE = Path("docs/run_matrix_coverage.md")

DIMENSIONS = {
    "mission_approach": ["direct_routing", "fuel_stop_routing"],
    "atmospheric": ["standard", "adverse_headwind", "adverse_weather", "favorable_tailwind"],
    "asset_availability": ["full", "c17_only", "c5_only", "degraded_asset"],
    "clearance_status": ["pre_cleared", "partial_clearance", "denied"],
}

def load_scenarios():
    scenarios = []
    for path in sorted(SCENARIO_DIR.glob("scn_*.yaml")):
        with open(path) as f:
            scenarios.append(yaml.safe_load(f))
    return scenarios


def compute_coverage(scenarios):
    """Build coverage dict: (dim1_val, dim2_val, dim3_val, dim4_val) -> list of scenario IDs."""
    coverage = defaultdict(list)
    for scn in scenarios:
        approach = scn.get("dimension_mission_approach", "unknown")
        atmospheric = scn.get("dimension_atmospheric", "unknown")
        assets = scn.get("dimension_asset_availability", "unknown")
        clearance = scn.get("dimension_clearance_status", "unknown")
        
        cell = (approach, atmospheric, assets, clearance)
        coverage[cell].append(scn["scenario_id"])
    return coverage


def generate_report(scenarios, coverage) -> str:
    lines = [
        "# MEG Run Matrix Coverage Report",
        "",
        f"**Generated:** {datetime.utcnow().strftime('%Y-%m-%d %H:%MZ')}",
        f"**Total scenarios:** {len(scenarios)}",
        "",
        "## Coverage Matrix",
        "",
    ]
    
    total_cells = (len(DIMENSIONS["mission_approach"]) * len(DIMENSIONS["atmospheric"]) *
                   len(DIMENSIONS["asset_availability"]) * len(DIMENSIONS["clearance_status"]))
    covered_cells = len(coverage)
    pct = (covered_cells / total_cells) * 100
    
    lines.append(f"**Coverage:** {covered_cells}/{total_cells} cells ({pct:.1f}%)")
    lines.append("")
    
    # Table: mission_approach x atmospheric
    lines.append("### Approach × Atmospheric Conditions")
    lines.append("")
    header = "| Approach \\ Atmospheric | " + " | ".join(DIMENSIONS["atmospheric"]) + " |"
    sep = "|---|" + "|".join(["---"] * len(DIMENSIONS["atmospheric"])) + "|"
    lines.append(header)
    lines.append(sep)
    
    for approach in DIMENSIONS["mission_approach"]:
        row = [approach]
        for atm in DIMENSIONS["atmospheric"]:
            matching = [scn_id for (a, at, _, _), ids in coverage.items()
                       if a == approach and at == atm for scn_id in ids]
            row.append(", ".join(matching) if matching else "—")
        lines.append("| " + " | ".join(row) + " |")
    
    lines.append("")
    lines.append("### Asset Availability × Clearance Status")
    lines.append("")
    header2 = "| Asset \\ Clearance | " + " | ".join(DIMENSIONS["clearance_status"]) + " |"
    sep2 = "|---|" + "|".join(["---"] * len(DIMENSIONS["clearance_status"])) + "|"
    lines.append(header2)
    lines.append(sep2)
    
    for asset in DIMENSIONS["asset_availability"]:
        row = [asset]
        for clr in DIMENSIONS["clearance_status"]:
            matching = [scn_id for (_, _, a, c), ids in coverage.items()
                       if a == asset and c == clr for scn_id in ids]
            row.append(", ".join(matching) if matching else "—")
        lines.append("| " + " | ".join(row) + " |")
    
    lines.append("")
    lines.append("## Scenario Inventory")
    lines.append("")
    lines.append("| ID | Name | Approach | Atmospheric | Assets | Clearance | Success |")
    lines.append("|---|---|---|---|---|---|---|")
    for scn in scenarios:
        success = "✓" if scn.get("expected_outcomes", {}).get("mission_success", True) else "✗"
        lines.append(
            f"| {scn['scenario_id']} | {scn.get('name', '—')} "
            f"| {scn.get('dimension_mission_approach','—')} "
            f"| {scn.get('dimension_atmospheric','—')} "
            f"| {scn.get('dimension_asset_availability','—')} "
            f"| {scn.get('dimension_clearance_status','—')} "
            f"| {success} |"
        )
    
    lines.append("")
    lines.append("## Gaps Identified")
    lines.append("")
    gaps = []
    for approach in DIMENSIONS["mission_approach"]:
        for atm in DIMENSIONS["atmospheric"]:
            for asset in DIMENSIONS["asset_availability"]:
                for clr in DIMENSIONS["clearance_status"]:
                    if (approach, atm, asset, clr) not in coverage:
                        gaps.append(f"- {approach} × {atm} × {asset} × {clr}")
    
    if gaps:
        lines.append(f"{len(gaps)} uncovered cells:")
        lines.extend(gaps[:20])
        if len(gaps) > 20:
            lines.append(f"  _(+{len(gaps)-20} more)_")
    else:
        lines.append("No gaps — full coverage achieved!")
    
    return "\n".join(lines)


if __name__ == "__main__":
    scenarios = load_scenarios()
    coverage = compute_coverage(scenarios)
    report = generate_report(scenarios, coverage)
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(report)
    print(f"Coverage report written to {OUTPUT_FILE}")
    print(f"Total scenarios: {len(scenarios)}")
    print(f"Covered cells: {len(coverage)}")
