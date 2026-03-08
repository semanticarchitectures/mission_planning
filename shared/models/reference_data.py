from datetime import datetime
from enum import Enum
from typing import Annotated
from pydantic import BaseModel, Field, field_validator
from .base import AppBaseModel


class ReferenceDataQuality(AppBaseModel):
    timeliness: datetime
    lineage: str
    fidelity: Annotated[float, Field(ge=0.0, le=1.0)]
    validity: bool
    linkage: str
    storage: str


class AirfieldRef(AppBaseModel):
    icao: str
    name: str
    country_code: str
    elevation_ft: int
    longest_runway_ft: int
    quality: ReferenceDataQuality

    @field_validator("icao")
    @classmethod
    def validate_icao(cls, v: str) -> str:
        if len(v) != 4:
            raise ValueError("ICAO code must be exactly 4 characters")
        return v.upper()


class AircraftType(str, Enum):
    C17 = "C17"
    C5 = "C5"
    KC135 = "KC135"
    KC46 = "KC46"
    C130 = "C130"
