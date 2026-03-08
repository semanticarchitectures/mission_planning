"""Natural Language interface data models."""

from pydantic import BaseModel, Field
from typing import Optional, Literal, Any
from datetime import datetime
from uuid import uuid4
from enum import Enum
from .base import AppBaseModel


class ConversationTurn(AppBaseModel):
    """A single turn in the NL conversation."""
    turn_id: str = Field(default_factory=lambda: str(uuid4()))
    role: Literal["planner", "system"]
    content: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    structured_action: Optional[dict] = None


class PendingAction(AppBaseModel):
    """An action awaiting planner confirmation."""
    action_id: str = Field(default_factory=lambda: str(uuid4()))
    action_type: str
    description: str
    payload: dict = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = None


class NLSessionContext(AppBaseModel):
    """Context for a planner's NL conversation session."""
    context_id: str = Field(default_factory=lambda: str(uuid4()))
    session_id: str
    planner_id: str = "default_planner"
    active_coa_id: Optional[str] = None
    conversation_history: list[ConversationTurn] = Field(default_factory=list)
    pending_confirmations: list[PendingAction] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class NLIntentType(str, Enum):
    """Intent types recognized by the NL parser."""
    UPDATE_PIP = "UPDATE_PIP"
    QUERY_COA = "QUERY_COA"
    UPDATE_TIMING = "UPDATE_TIMING"
    SELECT_COA = "SELECT_COA"
    REQUEST_SUMMARY = "REQUEST_SUMMARY"
    REQUEST_FRAGORD = "REQUEST_FRAGORD"
    CONFIRM_ACTION = "CONFIRM_ACTION"
    REJECT_ACTION = "REJECT_ACTION"
    UNKNOWN = "UNKNOWN"


class ParsedIntent(AppBaseModel):
    """Parsed user intent from natural language."""
    intent_type: NLIntentType
    confidence: float = Field(ge=0.0, le=1.0)
    extracted_fields: dict = Field(default_factory=dict)
    raw_input: str
    interpretation: str
