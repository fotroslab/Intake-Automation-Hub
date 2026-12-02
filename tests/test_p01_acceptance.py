"""Executable acceptance tests for the P01 automation hub bounded MVP.

Covers:
  - schema rejection (invalid intake payloads)
  - duplicate / idempotent handling
  - retry / dead-letter queue behavior
  - one-click replay
  - mandatory approval for confidence < 85%

These tests exercise the FastAPI app in-process with httpx ASGI transport.
No external services, no live customer data, no fabricated metrics.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from src.fotros_hub.main import app, crm, dlq, idempotency, runs, telemetry


def _reset_state() -> None:
    runs.clear()
    idempotency._cache.clear()
    dlq._entries.clear()
    telemetry.entries.clear()
    crm.deliveries.clear()


def test_schema_rejection_missing_required_fields():
    """Invalid intake payloads (missing channel/text) are rejected by the schema."""
    _reset_state()
    client = TestClient(app)

    resp = client.post("/intake", json={"channel": "email"})  # missing text
    assert resp.status_code in (400, 422), resp.text

    resp = client.post("/intake", json={"text": "hello"})  # missing channel
    assert resp.status_code in (400, 422), resp.text

    resp = client.post("/intake", json={"channel": "not_a_channel", "text": "hello"})
    assert resp.status_code in (400, 422), resp.text


def test_duplicate_idempotency_key_returns_cached_run():
    """Same idempotency key returns the cached run instead of reprocessing."""
    _reset_state()
    client = TestClient(app)

    key = "idem-key-abc-123"
    payload = {
        "channel": "email",
        "subject": "Duplicate test",
        "text": "This is a test message for idempotency.",
        "idempotency_key": key,
    }

    first = client.post("/intake", json=payload)
    assert first.status_code == 200, first.text
    first_body = first.json()
    first_run_id = first_body["run"]["run_id"]
    assert first_body["duplicate"] is False

    second = client.post("/intake", json=payload)
    assert second.status_code == 200, second.text
    second_body = second.json()
    assert second_body["duplicate"] is True
    assert second_body["run"]["run_id"] == first_run_id


def test_mandatory_approval_below_confidence_threshold():
    """Runs with classification confidence < 85% require human approval before delivery."""
    _reset_state()
    client = TestClient(app)

    # Low keyword overlap → low confidence → pending_approval, not delivered.
    payload = {
        "channel": "email",
        "subject": "Hello",
        "text": "Just saying hi and checking in.",
    }
    resp = client.post("/intake", json=payload)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["approval_required"] is True
    assert body["run"]["status"] == "pending_approval"
    assert body["run"]["delivery"] is None
    assert body["run"]["approval_required"] is True

    # Approving releases the run for delivery.
    run_id = body["run"]["run_id"]
    approve_resp = client.post(f"/approve/{run_id}")
    assert approve_resp.status_code == 200, approve_resp.text
    approved = approve_resp.json()["run"]
    assert approved["status"] == "delivered"
    assert approved["delivery"]["delivered"] is True


def test_retry_and_dead_letter_queue_behavior():
    """Delivery failures are retried, then dead-lettered after MAX_RETRIES."""
    _reset_state()
    client = TestClient(app)

    crm.fail_next = 3  # type: ignore[attr-defined]  # exhaust retries

    payload = {
        "channel": "email",
        "subject": "Hello",
        "text": "Just saying hi and checking in.",
    }
    resp = client.post("/intake", json=payload)
    assert resp.status_code == 200, resp.text
    assert resp.json()["approval_required"] is True

    run_id = resp.json()["run"]["run_id"]
    approve_resp = client.post(f"/approve/{run_id}")
    assert approve_resp.status_code == 200, approve_resp.text
    run = approve_resp.json()["run"]
    assert run["status"] == "dead_lettered", run
    assert run["dlq_entry_id"] is not None

    assert len(dlq.list()) >= 1

    # Re-enable delivery so replay can succeed.
    crm.fail_next = 0  # type: ignore[attr-defined]

    entry_id = run["dlq_entry_id"]
    replay_resp = client.post(f"/replay/{entry_id}")
    assert replay_resp.status_code == 200, replay_resp.text
    assert replay_resp.json()["replayed"] is True


def test_one_click_replay_delivers_successfully():
    """Replay of a DLQ entry can deliver when the message is high-confidence."""
    _reset_state()
    client = TestClient(app)

    crm.fail_next = 3  # type: ignore[attr-defined]
    payload = {
        "channel": "email",
        "subject": "Double charge on invoice",
        "text": "I was charged twice on my invoice and need a refund for the payment on my subscription receipt.",
    }
    resp = client.post("/intake", json=payload)
    assert resp.status_code == 200
    assert resp.json()["approval_required"] is False
    run = resp.json()["run"]
    assert run["status"] == "dead_lettered"
    crm.fail_next = 0  # type: ignore[attr-defined]

    entry_id = run["dlq_entry_id"]
    replay_resp = client.post(f"/replay/{entry_id}")
    assert replay_resp.status_code == 200
    new_run = replay_resp.json()["new_run"]
    assert new_run["status"] == "delivered"
    assert new_run["delivery"]["delivered"] is True


def test_high_confidence_auto_approved_and_delivered():
    """Confidence >= 85% auto-approves and delivers without human intervention."""
    _reset_state()
    client = TestClient(app)

    # Multiple keyword hits push rule confidence to 0.9 (>= 0.85 threshold).
    payload = {
        "channel": "email",
        "subject": "Double charge on invoice",
        "text": "I was charged twice on my invoice and need a refund for the payment on my subscription receipt.",
    }
    resp = client.post("/intake", json=payload)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["run"]["classification"]["confidence"] >= 0.85
    assert body["approval_required"] is False
    assert body["run"]["status"] == "delivered"
    assert body["run"]["delivery"]["delivered"] is True
    assert body["run"]["decision"]["auto_approved"] is True


def test_telemetry_records_per_stage():
    """Telemetry captures per-stage latency, cost, and SLA flags."""
    _reset_state()
    client = TestClient(app)

    payload = {
        "channel": "ticket",
        "subject": "Technical issue",
        "text": "The login page is not working and I get an error.",
    }
    client.post("/intake", json=payload)

    summary = telemetry.summary()
    assert summary["stages"] >= 1
    assert "total_latency_ms" in summary
    assert "sla_breaches" in summary
