from enum import Enum
from datetime import datetime
from pydantic import BaseModel, ConfigDict


class ClassificationLevel(str, Enum):
    UNCLASSIFIED = "UNCLASSIFIED"
    CUI = "CUI"
    SECRET = "SECRET"
    TOP_SECRET = "TOP_SECRET"


# Reusable ISO8601 type alias
ISO8601Timestamp = datetime


class MissionPriority(str, Enum):
    URGENT = "URGENT"
    ROUTINE = "ROUTINE"
    TRAINING = "TRAINING"


class AppBaseModel(BaseModel):
    model_config = ConfigDict(
        use_enum_values=True,
        validate_assignment=True,
        populate_by_name=True,
    )
