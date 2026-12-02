# Data Card — P01 Demonstration Records

Purpose: document the origin, license, and handling of every real record used in the P01 bounded MVP demonstration.

## Sources

| Source | Records | License | Accessed | Role |
|--------|---------|---------|----------|------|
| CFPB Consumer Complaint Database | 6 | CC0 (per API metadata) | 2026-12-02 | Email/ticket replay |
| UCI Machine Learning Repository — Online Retail | 3 | CC BY 4.0 (Daqing Chen) | 2026-12-02 | Order replay |

## How records are used

Records are **replayed through channel adapters** (`cfpb_email_replay`, `cfpb_ticket_replay`, `uci_order_replay`). They are not live customer traffic, not a statistical sample, and not an accuracy benchmark. No consumer narrative text was requested or stored. Only public structured fields needed by the workflow were retained; state, ZIP code, and other non-essential fields were omitted.

## Transformations

* CFPB: issue + sub-joined issue form the replay text; product/sub_product/company/company_response/submitted_via carried as metadata.
* UCI: invoice rows grouped by InvoiceNo; line items preserved unchanged (quantity, unit price); order total computed as quantity × unit price, rounded to 2 decimals; scenario label (complete_order / cancellation / missing_customer) assigned deterministically.

## Attribution

* CFPB: Consumer Financial Protection Bureau, Consumer Complaint Database, public API.
* UCI: Chen, D. — Online Retail, UCI Machine Learning Repository, https://doi.org/10.24432/C5BW33. CC BY 4.0 — attribution required.

## Data rights statement

No customer, patient, or employee identifying data is included. No synthetic data was created for this demonstration. Real, appropriately licensed inputs take priority; had synthetic fixtures been required, explicit owner approval would have been obtained first and the fixtures labeled synthetic.
