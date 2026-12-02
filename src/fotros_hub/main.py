"""FastAPI application for the P01 automation hub.

Routes:
  POST   /intake            — submit a message (simulated email/ticket/order intake)
  POST   /approve/{run_id}  — human approval for a pending_approval run
  POST   /replay/{entry_id} — one-click replay of a DLQ entry
  GET    /runs/{run_id}     — inspect a run
  GET    /runs              — list recent runs
  GET    /dlq               — list dead-letter queue entries
  GET    /telemetry         — per-stage latency / cost / SLA summary
  GET    /audit             — audit log locations
  GET    /health            — health check
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Path as PathParam
from fastapi.responses import JSONResponse

from .audit import AuditLogger
from .classifier import CONFIDENCE_GATE, run_classification
from .crm import SimulatedCRM
from .dlq import DeadLetterQueue
from .idempotency import IdempotencyStore
from .models import (
    Channel,
    Decision,
    DeliveryResult,
    Extraction,
    MessageIn,
    Run,
    RunStatus,
    TelemetryEntry,
)
from .telemetry import TelemetryCollector

APP_DIR = Path(__file__).resolve().parents[2]
AUDIT_DIR = APP_DIR / "data" / "audit"

app = FastAPI(title="fotros-lab P01 Automation Hub", version="1.0.0-mvp")

# In-process state (bounded MVP). Production would back these with Redis/Postgres.
runs: dict[str, Run] = {}
idempotency = IdempotencyStore()
dlq = DeadLetterQueue()
audit = AuditLogger(AUDIT_DIR)
crm = SimulatedCRM()
telemetry = TelemetryCollector()

MAX_RETRIES = 2
AUTO_APPROVE_THRESHOLD = CONFIDENCE_GATE  # 0.85


def _now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _record_telemetry(run: Run, stage: str, start: float, token_cost_usd: float, sla_ms: int) -> None:
    latency_ms = int((time.perf_counter() - start) * 1000)
    entry = telemetry.record(run.run_id, stage, latency_ms, token_cost_usd, sla_ms)
    run.telemetry.append(entry)
    audit.log_run_event(
        run,
        stage=stage,
        status="completed",
        latency_ms=entry.latency_ms,
        token_cost_usd=entry.token_cost_usd,
        detail={"within_sla": entry.within_sla, "sla_ms": entry.sla_ms},
    )


def _touch(run: Run) -> None:
    run.mark_updated()
    runs[run.run_id] = run


@app.get("/health")
def health():
    return {"status": "ok", "simulated_integrations": True}


@app.post("/intake")
def intake(message: MessageIn):
    """Submit an intake message and run it through the pipeline."""
    start_total = time.perf_counter()

    # 1. Idempotency check — duplicate keys return the cached run.
    if message.idempotency_key and idempotency.contains(message.idempotency_key):
        cached = idempotency.get(message.idempotency_key)
        assert cached is not None
        cached.status = RunStatus.rejected_duplicate
        _touch(cached)
        audit.log_run_event(
            cached,
            stage="intake",
            status="rejected_duplicate",
            detail={"reason": "duplicate idempotency key", "key": message.idempotency_key},
        )
        return JSONResponse(status_code=200, content={"run": cached.model_dump(), "duplicate": True})

    # 2. Create run.
    run = Run(
        channel=message.channel,
        subject=message.subject,
        text=message.text,
        metadata=dict(message.metadata),
        idempotency_key=message.idempotency_key,
        status=RunStatus.received,
    )
    runs[run.run_id] = run
    if message.idempotency_key:
        idempotency.set(message.idempotency_key, run)
    audit.log_run_event(run, stage="intake", status="received", detail={"channel": run.channel})

    # 3. Classify + extract.
    try:
        t0 = time.perf_counter()
        classification, extraction, _latency = run_classification(
            run.subject, run.text, run.channel
        )
        _record_telemetry(run, "classification_extraction", t0, token_cost_usd=0.00012, sla_ms=200)
        run.classification = classification
        run.extraction = extraction
        run.status = RunStatus.extracted
        _touch(run)
        audit.log_run_event(
            run,
            stage="classification_extraction",
            status="completed",
            detail={
                "category": classification.category,
                "classification_confidence": classification.confidence,
                "extraction_confidence": extraction.confidence,
            },
        )
    except Exception as exc:  # pragma: no cover - defensive
        run.status = RunStatus.failed
        run.error = str(exc)
        _touch(run)
        entry = dlq.add(run, f"classification/extraction error: {exc}")
        run.dlq_entry_id = entry.entry_id
        _touch(run)
        audit.log_run_event(run, stage="classification_extraction", status="failed", detail={"error": str(exc)})
        raise HTTPException(status_code=500, detail={"run_id": run.run_id, "error": str(exc), "dlq_entry_id": entry.entry_id})

    # 4. Confidence gate — human approval below threshold.
    conf = run.classification.confidence
    if conf < AUTO_APPROVE_THRESHOLD:
        run.decision = Decision(
            auto_approved=False,
            requires_human_approval=True,
            threshold=AUTO_APPROVE_THRESHOLD,
            reason=f"Confidence {conf} is below threshold {AUTO_APPROVE_THRESHOLD}.",
        )
        run.approval_required = True
        run.status = RunStatus.pending_approval
        _touch(run)
        audit.log_run_event(
            run,
            stage="confidence_gate",
            status="pending_approval",
            detail={"confidence": conf, "threshold": AUTO_APPROVE_THRESHOLD},
        )
        return {
            "run": run.model_dump(),
            "duplicate": False,
            "approval_required": True,
            "message": "Run awaits human approval before delivery.",
        }

    # 5. Auto-approved — attempt delivery.
    run.decision = Decision(
        auto_approved=True,
        requires_human_approval=False,
        threshold=AUTO_APPROVE_THRESHOLD,
        reason=f"Confidence {conf} meets threshold {AUTO_APPROVE_THRESHOLD}.",
    )
    run.approval_required = False
    _touch(run)
    audit.log_run_event(
        run,
        stage="confidence_gate",
        status="auto_approved",
        detail={"confidence": conf, "threshold": AUTO_APPROVE_THRESHOLD},
    )

    # 6. Delivery with retries — DLQ on exhaustion.
    attempt = 0
    delivered = False
    last_error = ""
    while attempt <= MAX_RETRIES and not delivered:
        attempt += 1
        run.retry_count = attempt - 1
        t0 = time.perf_counter()
        try:
            result: DeliveryResult = crm.deliver(run)
            _record_telemetry(run, "crm_delivery", t0, token_cost_usd=0.00005, sla_ms=500)
            if result.delivered:
                delivered = True
                run.delivery = result
                run.status = RunStatus.delivered
                _touch(run)
                audit.log_run_event(
                    run,
                    stage="crm_delivery",
                    status="delivered",
                    detail={"destination": result.destination, "attempt": attempt},
                )
            else:
                last_error = result.message or "delivery failed"
        except Exception as exc:  # pragma: no cover - defensive
            last_error = str(exc)
            _record_telemetry(run, "crm_delivery", t0, token_cost_usd=0.0, sla_ms=500)

        if not delivered and attempt <= MAX_RETRIES:
            # retry
            continue

    if not delivered:
        run.status = RunStatus.dead_lettered
        entry = dlq.add(run, last_error or "delivery failed after retries")
        run.dlq_entry_id = entry.entry_id
        _touch(run)
        audit.log_run_event(
            run,
            stage="crm_delivery",
            status="dead_lettered",
            detail={"reason": last_error, "dlq_entry_id": entry.entry_id, "retries": attempt - 1},
        )

    total_ms = int((time.perf_counter() - start_total) * 1000)
    audit.log_run_event(run, stage="pipeline_complete", status=run.status.value, detail={"total_latency_ms": total_ms})
    return {
        "run": run.model_dump(),
        "duplicate": False,
        "approval_required": False,
        "delivered": run.status == RunStatus.delivered,
        "dlq_entry_id": run.dlq_entry_id,
    }


@app.post("/approve/{run_id}")
def approve(run_id: str = PathParam(..., description="Run ID")):
    """Human approval gate: releases a pending_approval run for delivery."""
    run = runs.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    if run.status != RunStatus.pending_approval:
        raise HTTPException(
            status_code=400,
            detail=f"run is not pending approval (status={run.status.value})",
        )

    from datetime import datetime, timezone

    run.approved_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    run.decision = Decision(
        auto_approved=False,
        requires_human_approval=False,
        threshold=AUTO_APPROVE_THRESHOLD,
        reason="Manually approved by human reviewer.",
    )
    run.approval_required = False
    run.status = RunStatus.classified
    _touch(run)
    audit.log_run_event(run, stage="human_approval", status="approved", detail={"approved_at": run.approved_at})

    # Proceed to delivery.
    attempt = 0
    delivered = False
    last_error = ""
    while attempt <= MAX_RETRIES and not delivered:
        attempt += 1
        run.retry_count = attempt - 1
        t0 = time.perf_counter()
        try:
            result: DeliveryResult = crm.deliver(run)
            _record_telemetry(run, "crm_delivery", t0, token_cost_usd=0.00005, sla_ms=500)
            if result.delivered:
                delivered = True
                run.delivery = result
                run.status = RunStatus.delivered
                _touch(run)
                audit.log_run_event(
                    run,
                    stage="crm_delivery",
                    status="delivered",
                    detail={"destination": result.destination, "attempt": attempt, "approved": True},
                )
            else:
                last_error = result.message or "delivery failed"
        except Exception as exc:  # pragma: no cover
            last_error = str(exc)
            _record_telemetry(run, "crm_delivery", t0, token_cost_usd=0.0, sla_ms=500)
        if not delivered and attempt <= MAX_RETRIES:
            continue

    if not delivered:
        run.status = RunStatus.dead_lettered
        entry = dlq.add(run, last_error or "delivery failed after retries")
        run.dlq_entry_id = entry.entry_id
        _touch(run)
        audit.log_run_event(
            run,
            stage="crm_delivery",
            status="dead_lettered",
            detail={"reason": last_error, "dlq_entry_id": entry.entry_id, "retries": attempt - 1},
        )

    return {"run": run.model_dump(), "approved": True, "delivered": delivered, "dlq_entry_id": run.dlq_entry_id}


@app.post("/replay/{entry_id}")
def replay(entry_id: str = PathParam(..., description="DLQ entry ID")):
    """One-click replay of a dead-lettered entry through the full pipeline."""
    entry = dlq.get(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="DLQ entry not found")

    message = MessageIn(
        channel=entry.channel,
        subject=entry.subject,
        text=entry.text,
        metadata=dict(entry.metadata),
        idempotency_key=f"replay-{entry.entry_id}",
    )

    # Re-run intake (this creates a new run and re-attempts delivery).
    result = intake(message)

    # Mark the DLQ entry as replayed.
    dlq.mark_replayed(entry_id)
    audit.log_run_event(
        runs[result["run"]["run_id"]],
        stage="dlq_replay",
        status="replayed",
        detail={"source_entry_id": entry_id, "source_run_id": entry.run_id},
    )
    return {"replayed": True, "source_entry_id": entry_id, "new_run": result["run"]}


@app.get("/runs/{run_id}")
def get_run(run_id: str = PathParam(..., description="Run ID")):
    run = runs.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    return run


@app.get("/runs")
def list_runs(limit: int = 50):
    ordered = sorted(runs.values(), key=lambda r: r.created_at, reverse=True)
    return [r.model_dump() for r in ordered[:limit]]


@app.get("/dlq")
def list_dlq():
    return [e.model_dump() for e in dlq.list()]


@app.get("/telemetry")
def get_telemetry():
    return telemetry.summary()


@app.get("/audit")
def get_audit():
    return {
        "jsonl": str(AUDIT_DIR / "audit.jsonl"),
        "csv": str(AUDIT_DIR / "audit.csv"),
        "events_logged": sum(len(r.audit_event_ids) for r in runs.values()),
    }
