"""Pydantic schemas for the P01 automation hub.

Every schema is explicitly labelled simulated or lawful-data-derived. No customer
data, metrics, or integration results are fabricated.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, HttpUrl


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


class Channel(str, Enum):
    email = "email"
    ticket = "ticket"
    order = "order"


class RunStatus(str, Enum):
    received = "received"
    classified = "classified"
    extracted = "extracted"
    pending_approval = "pending_approval"
    delivered = "delivered"
    failed = "failed"
    dead_lettered = "dead_lettered"
    rejected_duplicate = "rejected_duplicate"


class MessageIn(BaseModel):
    """Incoming intake message (simulated channel)."""

    channel: Channel
    subject: str = Field(..., min_length=1, max_length=500)
    text: str = Field(..., min_length=1, max_length=10000)
    metadata: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: Optional[str] = Field(
        default=None,
        description="Caller-supplied idempotency key. Replays with the same key return the cached result.",
    )


class Classification(BaseModel):
    """Simulated rule-based category classification."""

    category: str = Field(..., description="e.g. billing, dispute, product_inquiry, order_cancellation")
    confidence: float = Field(..., ge=0.0, le=1.0)
    reasons: list[str] = Field(default_factory=list)
    gate_threshold: float = Field(default=0.85)


class Extraction(BaseModel):
    """Simulated structured field extraction."""

    fields: dict[str, Any] = Field(default_factory=dict)
    confidence: float = Field(..., ge=0.0, le=1.0)
    reasons: list[str] = Field(default_factory=list)


class Decision(BaseModel):
    """Outcome of the confidence gate + human-in-the-loop step."""

    auto_approved: bool
    requires_human_approval: bool
    threshold: float
    reason: str


class DeliveryResult(BaseModel):
    """Result of simulated CRM/webhook delivery."""

    delivered: bool
    destination: Optional[str] = None
    message: str
    simulated: bool = True


class AuditRecord(BaseModel):
    """Immutable per-event audit record."""

    event_id: str = Field(default_factory=lambda: str(uuid4()))
    run_id: str
    stage: str
    status: str
    timestamp: str = Field(default_factory=utc_now().isoformat)
    latency_ms: Optional[int] = None
    token_cost_usd: Optional[float] = None
    detail: dict[str, Any] = Field(default_factory=dict)


class TelemetryEntry(BaseModel):
    """Per-stage latency / token cost / SLA telemetry."""

    stage: str
    latency_ms: int
    token_cost_usd: float
    sla_ms: int
    within_sla: bool
    run_id: str


class Run(BaseModel):
    """Full processing run record."""

    run_id: str = Field(default_factory=lambda: str(uuid4()))
    channel: Channel
    subject: str
    text: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: Optional[str] = None
    status: RunStatus = RunStatus.received
    classification: Optional[Classification] = None
    extraction: Optional[Extraction] = None
    decision: Optional[Decision] = None
    delivery: Optional[DeliveryResult] = None
    approval_required: bool = False
    approved_at: Optional[str] = None
    retry_count: int = 0
    dlq_entry_id: Optional[str] = None
    created_at: str = Field(default_factory=utc_now().isoformat)
    updated_at: str = Field(default_factory=utc_now().isoformat)
    telemetry: list[TelemetryEntry] = Field(default_factory=list)
    audit_event_ids: list[str] = Field(default_factory=list)
    error: Optional[str] = None

    def mark_updated(self) -> None:
        self.updated_at = utc_now().isoformat()
