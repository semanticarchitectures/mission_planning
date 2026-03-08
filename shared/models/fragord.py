from __future__ import annotations
from datetime import datetime
from uuid import uuid4
from typing import Any, Optional
from pydantic import BaseModel, Field
from .base import AppBaseModel, ClassificationLevel


class PlanChange(AppBaseModel):
    """A single change in a FRAGORD."""
    change_type: str
    field: str
    old_value: Optional[Any] = None
    new_value: Any
    reason: str = ""
    field_path: Optional[str] = None
    change_reason: Optional[str] = None


class FRAGORD(AppBaseModel):
    """Fragmentary Order — communicates changes to an existing COA."""
    id: str = Field(default_factory=lambda: str(uuid4()))
    session_id: str
    base_coa_id: Optional[str] = None
    base_opord_id: Optional[str] = None
    fragord_number: int = Field(ge=1, default=1)
    issued_at: datetime = Field(default_factory=datetime.utcnow)
    issued_by: str = "system"
    reason: str = ""
    effective_time: datetime = Field(default_factory=datetime.utcnow)
    changes: list[PlanChange]
    summary: str = ""
    classification: ClassificationLevel = ClassificationLevel.UNCLASSIFIED
