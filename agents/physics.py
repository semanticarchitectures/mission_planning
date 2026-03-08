"""Physics-based calculations for mission planning."""

import math
from typing import Tuple


def haversine_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great circle distance in nautical miles."""
    R = 3440.065  # Earth radius in nm
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlambda/2)**2
    return R * 2 * math.asin(math.sqrt(a))


AIRPORT_COORDS = {
    "KDOV": (39.1305, -75.4672),
    "LICZ": (37.4017,  14.9238),
    "LPLA": (38.7617, -27.0908),
    "LXGB": (36.1511,  -5.3465),
    "EDDF": (50.0379,   8.5622),
    "LEMD": (40.4719,  -3.5626),
    "LIRF": (41.8003,  12.2388),
    "LFPG": (49.0097,   2.5479),
    "EGLL": (51.4775,  -0.4614),
    "BIKF": (63.9850, -22.6056),
    "RJTY": (35.5494, 139.3494),
    "PGUA": (13.5834, 144.9258),
    "PHIK": (21.4767,-158.0144),
}

# Aircraft performance (realistic but simplified)
AIRCRAFT_PERF = {
    "C17": {
        "cruise_ktas": 450,
        "max_fuel_lbs": 181054,
        "reserve_fuel_lbs": 15000,
        "oew_lbs": 282500,
        "max_payload_lbs": 170900,
        "min_runway_ft": 3000,
        # fuel burn lbs/nm interpolated from gross weight breakpoints
        "burn_table": [(400000, 30.0), (450000, 34.0), (500000, 38.0), (550000, 42.0), (585000, 45.0)],
    },
    "C5": {
        "cruise_ktas": 450,
        "max_fuel_lbs": 341850,
        "reserve_fuel_lbs": 20000,
        "oew_lbs": 379000,
        "max_payload_lbs": 270000,
        "min_runway_ft": 6000,
        "burn_table": [(550000, 42.0), (650000, 50.0), (750000, 58.0), (840000, 65.0)],
    },
}


def fuel_burn_per_nm(aircraft_type: str, gross_weight_lbs: float) -> float:
    """Linearly interpolate fuel burn lbs/nm from gross weight."""
    table = AIRCRAFT_PERF[aircraft_type]["burn_table"]
    if gross_weight_lbs <= table[0][0]:
        return table[0][1]
    if gross_weight_lbs >= table[-1][0]:
        return table[-1][1]
    for i in range(len(table)-1):
        w0, b0 = table[i]
        w1, b1 = table[i+1]
        if w0 <= gross_weight_lbs <= w1:
            t = (gross_weight_lbs - w0) / (w1 - w0)
            return b0 + t * (b1 - b0)
    return table[-1][1]


def max_range_nm(aircraft_type: str, payload_lbs: float) -> float:
    """Maximum range with given payload (full fuel, reserves held)."""
    perf = AIRCRAFT_PERF[aircraft_type]
    usable_fuel = perf["max_fuel_lbs"] - perf["reserve_fuel_lbs"]
    gross_at_takeoff = perf["oew_lbs"] + payload_lbs + perf["max_fuel_lbs"]
    burn = fuel_burn_per_nm(aircraft_type, gross_at_takeoff)
    return usable_fuel / burn


def fuel_required_nm(aircraft_type: str, payload_lbs: float, distance_nm: float) -> float:
    """Fuel required (lbs) to fly distance_nm with given payload. Includes reserves."""
    perf = AIRCRAFT_PERF[aircraft_type]
    gross_at_takeoff = perf["oew_lbs"] + payload_lbs + perf["max_fuel_lbs"]
    burn = fuel_burn_per_nm(aircraft_type, gross_at_takeoff)
    return burn * distance_nm + perf["reserve_fuel_lbs"]
