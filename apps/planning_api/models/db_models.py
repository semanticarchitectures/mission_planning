"""SQLAlchemy ORM models."""

from datetime import datetime
from sqlalchemy import Column, String, Text, DateTime, Boolean, Integer, ForeignKey
from apps.planning_api.database import Base


class PlanningSessionDB(Base):
    __tablename__ = "planning_sessions"

    id = Column(String, primary_key=True)
    classification = Column(String, nullable=False)
    pip_id = Column(String, nullable=False)
    pip_json = Column(Text, nullable=False)
    status = Column(String, nullable=False)
    mission_analysis_json = Column(Text, nullable=True)
    guidance_json = Column(Text, nullable=True)
    courses_of_action_json = Column(Text, nullable=False, default="[]")
    selected_coa_id = Column(String, nullable=True)
    approved_opord_json = Column(Text, nullable=True)
    fragords_json = Column(Text, nullable=False, default="[]")
    approval_chain_json = Column(Text, nullable=False, default="[]")
    nl_context_json = Column(Text, nullable=True)       # JSON of NLSessionContext per planner
    pending_action_json = Column(Text, nullable=True)   # JSON of PendingAction or null
    created_by = Column(String, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class APIKeyDB(Base):
    __tablename__ = "api_keys"

    id = Column(String, primary_key=True)
    key_hash = Column(String, unique=True, nullable=False)
    client_name = Column(String, nullable=False)
    active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    last_used_at = Column(DateTime, nullable=True)


class AuditLogDB(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    table_name = Column(String, nullable=False)
    record_id = Column(String, nullable=False)
    operation = Column(String, nullable=False)
    changed_fields = Column(Text, nullable=False)
    actor_id = Column(String, nullable=False)
    timestamp = Column(DateTime, nullable=False, default=datetime.utcnow)


class CourseOfActionDB(Base):
    """Database model for CourseOfAction."""
    __tablename__ = "course_of_actions"

    id = Column(String(36), primary_key=True, index=True)
    session_id = Column(String(36), ForeignKey("planning_sessions.id"), index=True)
    coa_json = Column(String, nullable=False)
    designator = Column(String(10), nullable=False)
    status = Column(String(20), nullable=False, default="DRAFT")
    created_at = Column(DateTime, nullable=False)


class FRAGORDDB(Base):
    """Database model for FRAGORD."""
    __tablename__ = "fragords"

    id = Column(String, primary_key=True)
    session_id = Column(String, ForeignKey("planning_sessions.id"), index=True, nullable=False)
    fragord_json = Column(Text, nullable=False)
    issued_by = Column(String, nullable=False)
    effective_time = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
