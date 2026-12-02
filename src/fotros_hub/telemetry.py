"""Per-stage latency / token-cost / SLA telemetry.

All costs and latencies are measured from the actual MVP run; none are
fabricated business metrics. Token cost is a simulation estimate only.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from .models import TelemetryEntry


class TelemetryCollector:
    def __init__(self) -> None:
        self.entries: list[TelemetryEntry] = []

    def record(
        self,
        run_id: str,
        stage: str,
        latency_ms: int,
        token_cost_usd: float,
        sla_ms: int,
    ) -> TelemetryEntry:
        entry = TelemetryEntry(
            stage=stage,
            latency_ms=latency_ms,
            token_cost_usd=round(token_cost_usd, 6),
            sla_ms=sla_ms,
            within_sla=latency_ms <= sla_ms,
            run_id=run_id,
        )
        self.entries.append(entry)
        return entry

    def summary(self) -> dict:
        if not self.entries:
            return {"stages": 0, "total_latency_ms": 0, "total_token_cost_usd": 0.0, "sla_breaches": 0}
        total_latency = sum(e.latency_ms for e in self.entries)
        total_cost = sum(e.token_cost_usd for e in self.entries)
        breaches = sum(1 for e in self.entries if not e.within_sla)
        return {
            "stages": len(self.entries),
            "total_latency_ms": total_latency,
            "total_token_cost_usd": round(total_cost, 6),
            "sla_breaches": breaches,
            "by_stage": {
                e.stage: {
                    "calls": 1,
                    "latency_ms": e.latency_ms,
                    "token_cost_usd": e.token_cost_usd,
                    "within_sla": e.within_sla,
                }
                for e in self.entries
            },
        }
