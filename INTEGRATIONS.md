# Integrations — Simulation Boundary

This document defines what is simulated in the P01 MVP and what would be required to make each integration live.

## Simulated integrations (current MVP)

| Integration | Current behavior | Production requirement |
|-------------|------------------|------------------------|
| Email inbox | `cfpb_email_replay` adapter reads a public CFPB record | IMAP/Graph/Gmail connector, OAuth, mailbox polling |
| Support ticket | `cfpb_ticket_replay` adapter reads a public CFPB record | Zendesk/Jira/ServiceNow API client + credentials |
| Order intake | `uci_order_replay` adapter reads a UCI invoice | E-commerce platform webhook (Shopify, WooCommerce, etc.) |
| CRM delivery | `SimulatedCRM` POSTs to `sim://crm.webhook/inbox` | Real CRM webhook URL, auth headers, retry/backoff policy |
| Classification | Rule-based keyword classifier | Trained ML/NLP model or LLM with evaluated prompts |
| Extraction | Regex field patterns | Trained extractor or LLM with schema validation |

## Honest labeling

Every delivery result carries `"simulated": true`. No integration result is presented as a live customer action. No real customer data leaves this process.

## Adding a live integration

1. Obtain owner authorization and credentials (never commit secrets to the repo).
2. Implement an adapter conforming to the `MessageIn` intake contract.
3. Replace the `SimulatedCRM.deliver` target with the real webhook.
4. Update `INTEGRATIONS.md` and `LIMITATIONS.md` to reflect the change.
5. Re-run acceptance tests; add integration tests against a test/sandbox endpoint.
