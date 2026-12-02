"""fotros_hub — P01 Enterprise AI Workflow & Multi-Channel Automation Hub backend.

This package implements the bounded MVP FastAPI backend: simulated email/ticket/order
intake, Pydantic classification + structured extraction, a confidence gate, human
approval routing for scores below 85%, idempotency keys, retries, a dead-letter queue
with one-click replay, CSV/JSON audit logs, and per-stage telemetry.

All external integrations (email, CRM, webhook) are simulated unless explicitly wired
to a real endpoint by the owner. See docs/INTEGRATIONS.md for the honest simulation
boundary.
"""

__version__ = "1.0.0-mvp"
