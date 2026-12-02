# Limitations — P01 Bounded MVP

This is a portfolio case study and bounded MVP, not a production system. The following limitations apply.

## Simulated capabilities (not live)

* **Classifier / extractor:** rule-based keyword matching only. No trained model, no accuracy, precision, or recall claims. Confidence scores reflect rule-match strength, not model probability.
* **Email / ticket / order transport:** simulated adapters replaying public records. No real mailbox, help-desk, or order system is connected.
* **CRM / webhook delivery:** simulated (`sim://crm.webhook/inbox`). No real CRM is updated. Wire a real outbound endpoint before production use.
* **Token cost:** a simulation estimate, not a real provider bill.

## Scope

* In-process state only (runs, idempotency cache, DLQ, telemetry held in memory). Restarting the server resets state.
* Single-tenant, no authentication, no authorization, no multi-user workspace.
* No real-time, event-driven, or scheduled execution; triggered by HTTP requests.
* The Streamlit Control Tower reads the same in-process state as the FastAPI backend when run locally against `http://localhost:8000`.

## Data

* Demonstration records are historical public records (CFPB complaints, UCI invoices), not live customer data.
* Not a statistical sample; complaints are not verified (per CFPB).
* No personally identifying customer data is included.

## What is NOT claimed

* No enterprise-grade, production-ready, audit-certified, or real-time capability.
* No guaranteed model score, ROI, causality, or business improvement.
* No live deployment or public hosting.

See `DATA_CARD.md` for source/license details and `INTEGRATIONS.md` for the simulation boundary.
