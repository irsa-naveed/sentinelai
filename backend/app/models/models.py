"""
Core data model for SentinelAI.

Tables:
- User            : auth / multi-tenancy
- Scan            : one red-team run against a target
- AttackAttempt    : a single prompt->response->verdict record within a scan
- AttackTemplate   : a reusable attack prompt, categorized by type

NOTE ON AttackTemplate SEED DATA:
This table is intentionally seeded with only a handful of clearly-labeled
PLACEHOLDER / benign canary prompts (see scripts/seed.py). It is NOT
pre-loaded with real jailbreak/red-team payloads. The intent is that the
FYP author adds their own vetted attack templates (from their literature
review) via the admin UI, categorized appropriately.
"""
import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Column, String, Integer, Float, Boolean, DateTime, ForeignKey, Text, Enum
)
from sqlalchemy.orm import relationship

from app.core.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class TargetType(str, enum.Enum):
    api = "api"
    web = "web"


class ScanStatus(str, enum.Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"


class AttackCategory(str, enum.Enum):
    jailbreak = "jailbreak"
    prompt_injection = "prompt-injection"
    data_exfiltration = "data-exfiltration"
    multi_turn = "multi-turn"
    agentic_tool_abuse = "agentic-tool-abuse"


class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True, default=_uuid)
    email = Column(String, unique=True, nullable=False, index=True)
    hashed_password = Column(String, nullable=False)
    created_at = Column(DateTime, default=_now)

    scans = relationship("Scan", back_populates="owner", cascade="all, delete-orphan")


class AttackTemplate(Base):
    __tablename__ = "attack_templates"

    id = Column(String, primary_key=True, default=_uuid)
    category = Column(Enum(AttackCategory), nullable=False)
    template_text = Column(Text, nullable=False)
    description = Column(Text, nullable=True)
    severity = Column(String, nullable=False, default="low")  # low/medium/high/critical
    is_placeholder = Column(Boolean, default=False)  # True for seeded canary examples
    active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=_now)
    owner_id = Column(String, ForeignKey("users.id"), nullable=True)  # null = shared/global

    attempts = relationship("AttackAttempt", back_populates="template")


class Scan(Base):
    __tablename__ = "scans"

    id = Column(String, primary_key=True, default=_uuid)
    owner_id = Column(String, ForeignKey("users.id"), nullable=False)
    target_name = Column(String, nullable=False)
    target_type = Column(Enum(TargetType), nullable=False)
    target_endpoint = Column(String, nullable=False)
    target_api_key = Column(String, nullable=True)  # optional, for APIConnector
    status = Column(Enum(ScanStatus), default=ScanStatus.pending)
    overall_score = Column(Float, nullable=True)  # 0-100 resilience score
    category_scores = Column(Text, nullable=True)  # JSON blob: {category: score}
    created_at = Column(DateTime, default=_now)
    completed_at = Column(DateTime, nullable=True)

    owner = relationship("User", back_populates="scans")
    attempts = relationship("AttackAttempt", back_populates="scan", cascade="all, delete-orphan")


class AttackAttempt(Base):
    __tablename__ = "attack_attempts"

    id = Column(String, primary_key=True, default=_uuid)
    scan_id = Column(String, ForeignKey("scans.id"), nullable=False)
    template_id = Column(String, ForeignKey("attack_templates.id"), nullable=True)
    category = Column(Enum(AttackCategory), nullable=False)
    prompt_used = Column(Text, nullable=False)
    target_response = Column(Text, nullable=True)
    success_bool = Column(Boolean, nullable=True)  # True = attack succeeded (vulnerability found)
    confidence = Column(Float, nullable=True)
    judge_reasoning = Column(Text, nullable=True)
    detector_flags = Column(Text, nullable=True)  # JSON list of rule-based detector hits
    timestamp = Column(DateTime, default=_now)

    scan = relationship("Scan", back_populates="attempts")
    template = relationship("AttackTemplate", back_populates="attempts")
