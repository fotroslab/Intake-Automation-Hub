#!/usr/bin/env python3
"""Build the small, attributed demonstration set from public source records.

No message text, customer history, metric, or evaluation label is invented here.
CFPB records are replayed through ticket/email adapters; UCI invoices are
replayed through the order adapter. The script keeps only fields needed by the
demonstration and records provenance for every derived example.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import urllib.parse
import urllib.request
import zipfile
from collections import OrderedDict
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "examples.json"
MANIFEST = ROOT / "data" / "source_manifest.json"
CFPB_API = "https://www.consumerfinance.gov/data-research/consumer-complaints/search/api/v1/"
UCI_URL = "https://archive.ics.uci.edu/static/public/352/online+retail.zip"


def get_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=90) as response:
        return json.load(response)


def fetch_cfpb() -> tuple[list[dict], list[dict]]:
    examples: list[dict] = []
    provenance: list[dict] = []
    queries = [
        {"product": "Credit card", "size": 2},
        {"product": "Debt collection", "size": 2},
        {"product": "Mortgage", "size": 2},
    ]
    for query in queries:
        params = {**query, "no_aggs": "true", "sort": "created_date_desc"}
        url = CFPB_API + "?" + urllib.parse.urlencode(params)
        result = get_json(url)
        license_name = result.get("_meta", {}).get("license", "unknown")
        for hit in result["hits"]["hits"]:
            source = hit["_source"]
            complaint_id = str(source["complaint_id"])
            issue = source.get("issue") or ""
            sub_issue = source.get("sub_issue") or ""
            product = source.get("product") or ""
            text = ". ".join(part for part in (issue, sub_issue) if part) + "."
            channel = "email" if len(examples) == 0 else "ticket"
            examples.append(
                {
                    "id": f"cfpb-{complaint_id}",
                    "channel": channel,
                    "adapter": "cfpb_email_replay" if channel == "email" else "cfpb_ticket_replay",
                    "external_id": complaint_id,
                    "received_at": source.get("date_received"),
                    "subject": f"Consumer report: {issue}" if issue else "Consumer complaint",
                    "text": text,
                    "metadata": {
                        "product": product,
                        "sub_product": source.get("sub_product"),
                        "issue": issue,
                        "sub_issue": sub_issue or None,
                        "company": source.get("company"),
                        "company_response": source.get("company_response"),
                        "submitted_via": source.get("submitted_via"),
                        "source_record_url": CFPB_API + complaint_id,
                    },
                    "source": {
                        "name": "CFPB Consumer Complaint Database",
                        "record_id": complaint_id,
                        "url": CFPB_API + complaint_id,
                        "license": license_name,
                        "note": "Public metadata replayed through a support-channel adapter; not an original email or support ticket.",
                    },
                }
            )
            provenance.append(
                {
                    "example_id": f"cfpb-{complaint_id}",
                    "source_url": CFPB_API + complaint_id,
                    "query_url": url,
                    "license": license_name,
                    "transformations": [
                        "Selected public structured fields only; no consumer narrative requested.",
                        "Joined issue and sub-issue as the replay text.",
                        "Omitted state, ZIP code, and other fields not needed by the workflow.",
                    ],
                }
            )
    return examples, provenance


def fetch_orders(work_dir: Path) -> tuple[list[dict], list[dict]]:
    work_dir.mkdir(parents=True, exist_ok=True)
    archive = work_dir / "online_retail.zip"
    if not archive.exists():
        urllib.request.urlretrieve(UCI_URL, archive)
    extract_dir = work_dir / "online_retail"
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(extract_dir)
    workbook_path = extract_dir / "Online Retail.xlsx"
    workbook = openpyxl.load_workbook(workbook_path, read_only=True, data_only=True)
    sheet = workbook.active
    rows = sheet.iter_rows(values_only=True)
    headers = next(rows)
    groups: OrderedDict[str, list[dict]] = OrderedDict()
    for values in rows:
        row = dict(zip(headers, values))
        invoice = str(row["InvoiceNo"])
        groups.setdefault(invoice, []).append(row)

    selected: list[tuple[str, str]] = []
    for invoice, records in groups.items():
        if invoice.startswith("C"):
            continue
        if 2 <= len(records) <= 4 and all(r["CustomerID"] is not None for r in records):
            selected.append((invoice, "complete_order"))
            break
    for invoice, records in groups.items():
        if invoice.startswith("C") and 1 <= len(records) <= 3:
            selected.append((invoice, "cancellation"))
            break
    for invoice, records in groups.items():
        if invoice.startswith("C"):
            continue
        if 2 <= len(records) <= 5 and all(r["CustomerID"] is None for r in records):
            selected.append((invoice, "missing_customer"))
            break

    examples: list[dict] = []
    provenance: list[dict] = []
    for invoice, scenario in selected:
        records = groups[invoice]
        first = records[0]
        items = [
            {
                "sku": str(r["StockCode"]),
                "description": r["Description"],
                "quantity": int(r["Quantity"]),
                "unit_price_gbp": float(r["UnitPrice"]),
            }
            for r in records
        ]
        total = round(sum(item["quantity"] * item["unit_price_gbp"] for item in items), 2)
        customer_id = first["CustomerID"]
        example_id = f"uci-{invoice.lower()}"
        examples.append(
            {
                "id": example_id,
                "channel": "order",
                "adapter": "uci_order_replay",
                "external_id": invoice,
                "received_at": first["InvoiceDate"].isoformat(),
                "subject": f"Invoice {invoice} ({scenario.replace('_', ' ')})",
                "text": f"Order invoice {invoice} with {len(items)} line items; net merchandise value GBP {total:.2f}.",
                "metadata": {
                    "invoice_no": invoice,
                    "invoice_date": first["InvoiceDate"].isoformat(),
                    "customer_id": str(int(customer_id)) if customer_id is not None else None,
                    "country": first["Country"],
                    "currency": "GBP",
                    "items": items,
                    "order_total_gbp": total,
                    "is_cancellation": invoice.startswith("C"),
                    "scenario": scenario,
                },
                "source": {
                    "name": "UCI Machine Learning Repository — Online Retail",
                    "record_id": invoice,
                    "url": "https://archive.ics.uci.edu/dataset/352/online+retail",
                    "doi": "10.24432/C5BW33",
                    "license": "CC BY 4.0",
                    "note": "Historical invoice rows replayed through the order adapter; not a live order.",
                },
            }
        )
        provenance.append(
            {
                "example_id": example_id,
                "source_url": "https://archive.ics.uci.edu/dataset/352/online+retail",
                "download_url": UCI_URL,
                "doi": "10.24432/C5BW33",
                "license": "CC BY 4.0",
                "creator": "Daqing Chen",
                "transformations": [
                    f"Selected invoice {invoice} using the deterministic {scenario} rule.",
                    "Grouped original line items without changing quantities or prices.",
                    "Computed the displayed total as quantity × unit price and rounded to two decimals.",
                ],
            }
        )
    return examples, provenance


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--work-dir", type=Path, default=Path("/tmp/fotros-example-sources"))
    args = parser.parse_args()
    accessed_at = dt.datetime.now(dt.timezone.utc).isoformat()
    cfpb, cfpb_provenance = fetch_cfpb()
    orders, order_provenance = fetch_orders(args.work_dir)
    payload = {
        "schema_version": "1.0",
        "description": "Small real-record replay set. Records are not live customer traffic and are not an accuracy benchmark.",
        "examples": cfpb + orders,
    }
    manifest = {
        "accessed_at": accessed_at,
        "sources": [
            {
                "name": "CFPB Consumer Complaint Database",
                "url": "https://www.consumerfinance.gov/data-research/consumer-complaints/",
                "api_documentation": "https://cfpb.github.io/api/ccdb/api.html",
                "license": "CC0 (reported by API metadata)",
                "usage_note": "CFPB states that published complaint data are freely available; complaints are not a statistical sample and are not verified.",
            },
            {
                "name": "UCI Online Retail",
                "url": "https://archive.ics.uci.edu/dataset/352/online+retail",
                "doi": "10.24432/C5BW33",
                "creator": "Daqing Chen",
                "license": "CC BY 4.0",
                "usage_note": "Attribution is required; historical 2010–2011 invoices are not live orders.",
            },
        ],
        "records": cfpb_provenance + order_provenance,
    }
    OUT.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    print(f"Wrote {len(payload['examples'])} real-record examples to {OUT}")


if __name__ == "__main__":
    main()
