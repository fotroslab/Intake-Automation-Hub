# P01 — Enterprise AI Workflow & Multi-Channel Automation Hub

**fotros lab** · https://github.com/fotroslab 
Skills: AI Automation · AI Workflow Automation · Workflow Automation · AI Integration · n8n · AI Agents · Business Analysis · FastAPI · Streamlit

> **Bounded MVP.** A self-contained demonstration of an enterprise AI workflow hub: simulated email/ticket/order intake → Pydantic classification + structured extraction → confidence gate (human approval below 85%) → simulated CRM/webhook delivery, with idempotency keys, retries, a dead-letter queue with one-click replay, CSV/JSON audit logs, and per-stage latency/token-cost/SLA telemetry.

## What this is

A portfolio case study (not a production system) showing how to wire together the capabilities clients ask for on Freelancer.com and Karlancer:

* **AI automation / integration** — multi-channel intake routed through a single pipeline
* **n8n** — directly importable workflow JSON files (`n8n_workflows/*.json`)
* **AI agents** — classification + structured extraction with a human-in-the-loop gate
* **Business analysis** — per-stage telemetry, SLA tracking, cost visibility
* **FastAPI** — the backend API
* **Streamlit** — the Control Tower UI

## What is simulated vs real

| Item | Status | Notes |
|------|--------|-------|
| Classifier / extractor | Simulated | Rule-based keyword matching; no trained model, no accuracy claims |
| Email / ticket / order transport | Simulated | Replays public records through channel adapters |
| CRM / webhook delivery | Simulated | `sim://crm.webhook/inbox`; wire a real endpoint before production |
| Demonstration records | Real source records | CFPB complaints (CC0) and UCI Online Retail invoices (CC BY 4.0), replayed — not live customer traffic |
| Metrics / telemetry | Measured from runs | Latency and cost are measured during the MVP run; cost is an estimate |

See `docs/INTEGRATIONS.md` for the honest simulation boundary and `DATA_CARD.md` for data provenance.

## Repository contents

```
Portfolio delivery/
├── README.md
├── DATA_CARD.md
├── LIMITATIONS.md
├── INTEGRATIONS.md
├── requirements.txt
├── src/fotros_hub/ # FastAPI backend (models, classifier, idempotency, DLQ, audit, telemetry, CRM)
├── app/control_tower.py # Streamlit Control Tower
├── tests/test_p01_acceptance.py # 7 executable acceptance tests
├── n8n_workflows/ # Directly importable n8n workflow JSON
│ ├── email_intake_to_crm.json
│ └── order_processing.json
├── data/ # Real-record demonstration set + source manifest
│ ├── examples.json
│ └── source_manifest.json
├── data/audit/ # audit.jsonl + audit.csv (generated at runtime)
├── docs/
│ ├── index.html # Static GitHub Pages site
│ ├── project_walkthrough.pdf # English public walkthrough
│ └── assets/architecture.svg # Custom architecture diagram
└── Client handoff/ # Private owner material (not public)
```

## Quick start

### Backend (FastAPI)

```bash
cd "Portfolio delivery"
pip install -r requirements.txt
python -m uvicorn src.fotros_hub.main:app --reload
```

Open `http://localhost:8000/docs` for the interactive OpenAPI API.

Key endpoints:

* `POST /intake` — submit a message (channel, subject, text, optional idempotency key)
* `POST /approve/{run_id}` — human approval for a `pending_approval` run
* `POST /replay/{entry_id}` — one-click replay of a dead-lettered entry
* `GET /runs/{run_id}` — inspect a run
* `GET /dlq` — list dead-letter queue entries
* `GET /telemetry` — per-stage latency / cost / SLA summary
* `GET /audit` — audit log locations

### Streamlit Control Tower

```bash
cd "Portfolio delivery"
pip install streamlit
streamlit run app/control_tower.py
```

The Control Tower provides Dashboard, Intake Simulator, Approval Queue, Dead-Letter Queue (with replay), Audit Logs, and Telemetry views.

### Run the acceptance tests

```bash
cd "Portfolio delivery"
pip install pytest httpx
python -m pytest tests/test_p01_acceptance.py -v
```

Covers: schema rejection, duplicate/idempotent handling, mandatory approval below 85%, retry/DLQ behavior, one-click replay, high-confidence auto-delivery, and telemetry recording.

## Acceptance criteria (bounded MVP)

* [x] FastAPI backend + Streamlit Control Tower + importable `n8n_workflows/*.json`
* [x] Simulated email/ticket/order intake → Pydantic classification/extraction
* [x] Confidence gate; human approval required for scores below 85%
* [x] Simulated CRM/webhook delivery
* [x] Idempotency keys (duplicate key returns cached run)
* [x] Retries → dead-letter queue with one-click replay
* [x] CSV + JSON audit logs
* [x] Per-stage latency / token-cost / SLA telemetry
* [x] High-contrast Slate/Charcoal UI, 8px spacing discipline, custom SVG architecture diagram
* [x] Executable acceptance tests
* [x] Honest documentation of simulated vs live integrations

## Data card

See `DATA_CARD.md` for source, license, attribution, and transformation notes for every demonstration record.

## Limitations

See `LIMITATIONS.md`. In summary: no live integrations, no trained model, no real customer data, in-process state only, simulated token-cost estimates.

## License

This portfolio case study is authored by fotros lab (https://github.com/fotroslab). Third-party data (CFPB, UCI) remains under its original license. No client or customer data is included.

---

*Public repository contents are English only. Private owner-facing material (Persian walkthrough, marketplace packages, guides) lives under `Client handoff/` and is not part of the public repository.*
