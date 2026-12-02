"""Deterministic simulated classifier + structured extractor.

This is a rule-based, keyword-driven simulation used only to demonstrate the
workflow shape. It is NOT a trained model, and its outputs are not accuracy
claims. Confidence scores reflect rule-match strength, not model probability.
"""

from __future__ import annotations

import re
import time

from .models import Channel, Classification, Extraction

# Threshold below which human approval is mandatory (per P01 spec).
CONFIDENCE_GATE = 0.85

_CATEGORY_KEYWORDS = {
    "billing": [
        "charge", "billing", "invoice", "refund", "payment", "paid", "overcharge",
        "double charge", "receipt", "subscription",
    ],
    "dispute": [
        "dispute", "unauthorized", "fraud", "not mine", "chargeback", "stolen card",
        "disputed transaction",
    ],
    "product_inquiry": [
        "product", "feature", "how to", "question", "information", "availability",
        "specification", "compatible",
    ],
    "order_cancellation": [
        "cancel", "cancellation", "refund my order", "stop order", "return order",
        "undo purchase",
    ],
    "technical_support": [
        "error", "bug", "crash", "not working", "broken", "login", "password",
        "technical", "support",
    ],
}

_FIELD_PATTERNS = {
    "order_number": re.compile(r"\b(?:order|invoice|#)\s*([A-Za-z0-9]{4,})\b", re.I),
    "amount": re.compile(r"(?:GBP|USD|\$|£)\s*([0-9]+(?:\.[0-9]{1,2})?)", re.I),
    "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "date": re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
}


def _match_score(text: str, keywords: list[str]) -> tuple[float, list[str]]:
    lowered = text.lower()
    hits = [kw for kw in keywords if kw in lowered]
    if not hits:
        return 0.0, []
    # Rule strength: fraction of category keywords matched, capped at 0.9 so the
    # gate remains meaningful and human review is exercised in the demo.
    return min(0.9, 0.5 + 0.1 * len(hits)), hits


def classify(subject: str, text: str, channel: Channel) -> Classification:
    combined = f"{subject} {text}".lower()
    best_category = "general_inquiry"
    best_score = 0.2
    best_reasons: list[str] = ["No strong keyword match; default general inquiry."]

    for category, keywords in _CATEGORY_KEYWORDS.items():
        score, hits = _match_score(combined, keywords)
        if score > best_score:
            best_category = category
            best_score = score
            best_reasons = [f"Keyword match: {h}" for h in hits]

    # Slight channel adjustment to keep the demo deterministic but varied.
    if channel == Channel.order and best_category == "general_inquiry":
        best_category = "order_inquiry"
        best_score = max(best_score, 0.55)
        best_reasons.append("Order channel detected without a stronger category match.")

    return Classification(
        category=best_category,
        confidence=round(best_score, 2),
        reasons=best_reasons,
        gate_threshold=CONFIDENCE_GATE,
    )


def extract(subject: str, text: str, channel: Channel) -> Extraction:
    fields: dict[str, object] = {}
    reasons: list[str] = []

    combined = f"{subject} {text}"
    for name, pattern in _FIELD_PATTERNS.items():
        matches = pattern.findall(combined)
        if matches:
            fields[name] = matches if len(matches) > 1 else matches[0]
            reasons.append(f"Extracted {name}: {matches[:3]}")

    if channel == Channel.order:
        fields["channel_type"] = "order"
        reasons.append("Channel marked as order; line items should be reconciled with the invoice adapter.")

    if not fields:
        reasons.append("No structured fields detected by rule patterns.")

    # Confidence reflects rule coverage, not extraction accuracy.
    confidence = 0.9 if fields else 0.3

    return Extraction(fields=fields, confidence=round(confidence, 2), reasons=reasons)


def run_classification(subject: str, text: str, channel: Channel) -> tuple[Classification, Extraction, float]:
    """Run classification + extraction and return both plus stage latency seconds."""
    start = time.perf_counter()
    classification = classify(subject, text, channel)
    extraction = extract(subject, text, channel)
    latency = time.perf_counter() - start
    return classification, extraction, latency
