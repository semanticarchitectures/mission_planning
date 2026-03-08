"""Operation Order (OPORD) — 5-paragraph format per joint doctrine."""

from pydantic import BaseModel, Field
from datetime import datetime
from uuid import uuid4
from .base import AppBaseModel


class OPORDSituation(AppBaseModel):
    """Paragraph 1: Situation."""
    area_of_operations: str = ""
    enemy_forces: str = "No known threat to airlift operations."
    friendly_forces: str = ""
    attachments_detachments: str = ""
    civil_considerations: str = ""


class OPORDExecution(AppBaseModel):
    """Paragraph 3: Execution — concept of operations and tasks."""
    concept_of_operations: str
    aircraft_type: str
    number_of_legs: int
    leg_summaries: list[str] = Field(default_factory=list)  # e.g. ["KDOV→LPLA: 2288nm, 5.1h"]
    total_distance_nm: float
    total_fuel_lbs: float
    mission_duration_hours: float
    special_instructions: list[str] = Field(default_factory=list)


class OPORDSustainment(AppBaseModel):
    """Paragraph 4: Sustainment."""
    cargo_description: str
    cargo_weight_lbs: float
    fuel_required_lbs: float
    fuel_stops: list[str] = Field(default_factory=list)
    ground_time_per_stop_min: float = 90.0


class OPORDCommandSignal(AppBaseModel):
    """Paragraph 5: Command and Signal."""
    commander: str = "Mission Commander"
    succession_of_command: str = ""
    signal_plan: str = "Standard AMC communications plan applies."
    reports_required: list[str] = Field(default_factory=list)


class OperationOrder(AppBaseModel):
    """Full OPORD in 5-paragraph format."""
    opord_id: str = Field(default_factory=lambda: str(uuid4()))
    session_id: str
    coa_id: str
    classification: str = "UNCLASSIFIED"
    dtg: str  # Date-Time Group, e.g. "081200ZMAR26"
    issuing_unit: str = "AMC Planning Cell"
    references: list[str] = Field(default_factory=list)

    paragraph_1_situation: OPORDSituation = Field(default_factory=OPORDSituation)
    paragraph_2_mission: str   # who/what/when/where/why in one sentence
    paragraph_3_execution: OPORDExecution
    paragraph_4_sustainment: OPORDSustainment
    paragraph_5_command_signal: OPORDCommandSignal = Field(default_factory=OPORDCommandSignal)

    generated_at: datetime = Field(default_factory=datetime.utcnow)
    generating_agent: str = "opord_generator_v1"
