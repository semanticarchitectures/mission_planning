from __future__ import annotations
from datetime import datetime
from uuid import uuid4
from typing import Optional, Annotated
from pydantic import BaseModel, Field, field_validator, model_validator
from .base import AppBaseModel, ClassificationLevel, MissionPriority
from .reference_data import AirfieldRef, AircraftType


class Constraint(AppBaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    description: str
    source: str
    hard: bool
    quality: 'ReferenceDataQuality'

    @model_validator(mode="after")
    def validate_source(self) -> Constraint:
        if not self.source or not self.source.strip():
            raise ValueError("source must be a non-empty string")
        return self


class Restraint(AppBaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    description: str
    source: str
    hard: bool
    quality: 'ReferenceDataQuality'

    @model_validator(mode="after")
    def validate_source(self) -> Restraint:
        if not self.source or not self.source.strip():
            raise ValueError("source must be a non-empty string")
        return self


class CargoItem(AppBaseModel):
    item_id: str
    description: str
    weight_lbs: Annotated[float, Field(ge=0.0)]
    length_in: Annotated[float, Field(ge=0.0)]
    width_in: Annotated[float, Field(ge=0.0)]
    height_in: Annotated[float, Field(ge=0.0)]
    hazmat: bool = False
    hazmat_class: Optional[str] = None


class PassengerManifest(AppBaseModel):
    count: Annotated[int, Field(ge=0)]
    special_needs: list[str] = Field(default_factory=list)
    clearance_level: ClassificationLevel = ClassificationLevel.UNCLASSIFIED


class PayloadSpec(AppBaseModel):
    cargo_items: list[CargoItem] = Field(default_factory=list)
    passengers: PassengerManifest
    total_weight_lbs: float
    total_volume_cuft: float

    @model_validator(mode="after")
    def validate_total_weight(self) -> PayloadSpec:
        cargo_weight = sum(item.weight_lbs for item in self.cargo_items)
        passenger_weight = self.passengers.count * 220
        expected_total = cargo_weight + passenger_weight
        if abs(self.total_weight_lbs - expected_total) > 0.01:
            raise ValueError(
                f"total_weight_lbs ({self.total_weight_lbs}) must equal "
                f"cargo weight ({cargo_weight}) + passenger weight ({passenger_weight})"
            )
        return self


class RoutingSpec(AppBaseModel):
    origin: AirfieldRef
    destination: AirfieldRef
    alternates: list[AirfieldRef] = Field(default_factory=list)
    waypoints: list[str] = Field(default_factory=list)
    distance_nm: Annotated[float, Field(gt=0.0)]


class TimingSpec(AppBaseModel):
    earliest_departure: datetime
    required_arrival: datetime
    hard_deadline: bool = False

    @model_validator(mode="after")
    def validate_timing(self) -> TimingSpec:
        if self.required_arrival <= self.earliest_departure:
            raise ValueError("required_arrival must be after earliest_departure")
        return self


class HQGuidance(AppBaseModel):
    operational_approach: str
    planning_order_ref: Optional[str] = None
    commanders_initial_guidance: str


class AvailableAssets(AppBaseModel):
    aircraft_types_authorized: list[AircraftType]
    tail_numbers_available: list[str] = Field(default_factory=list)
    crew_ids_available: list[str] = Field(default_factory=list)


class PlanningInitiationPackage(AppBaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    created_at: datetime = Field(default_factory=datetime.utcnow)
    classification: ClassificationLevel = ClassificationLevel.UNCLASSIFIED
    priority: MissionPriority
    hq_guidance: HQGuidance
    payload: PayloadSpec
    routing: RoutingSpec
    timing: TimingSpec
    constraints: list[Constraint] = Field(default_factory=list)
    restraints: list[Restraint] = Field(default_factory=list)
    available_assets: AvailableAssets
    requester_unit: str
    requester_contact: str
    requester_authority: str


# Import ReferenceDataQuality here to avoid circular imports
from .reference_data import ReferenceDataQuality

Constraint.model_rebuild()
Restraint.model_rebuild()
