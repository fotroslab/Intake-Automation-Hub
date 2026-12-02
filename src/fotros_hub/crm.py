"""Simulated CRM / webhook delivery.

Delivery is simulated unless the owner wires a real outbound webhook. The
simulation marks the payload as delivered and records the destination; no real
customer data leaves this process.
"""

from __future__ import annotations

import time
from typing import Optional

from pydantic import BaseModel, Field

from .models import Run


class DeliveryResult(BaseModel):
    delivered: bool
    destination: Optional[str] = None
    message: str
    simulated: bool = True


class SimulatedCRM:
    def __init__(self, default_destination: str = "sim://crm.webhook/inbox") -> None:
        self.default_destination = default_destination
        self.deliveries: list[dict] = []
        # Test-only toggle: force the next N deliveries to fail.
        self.fail_next: int = 0

    def deliver(
        self,
        run: Run,
        destination: Optional[str] = None,
        fail: bool = False,
    ) -> DeliveryResult:
        dest = destination or self.default_destination
        start = time.perf_counter()
        # Simulate network round-trip.
        time.sleep(0.005)
        latency_ms = int((time.perf_counter() - start) * 1000)

        record = {
            "run_id": run.run_id,
            "destination": dest,
            "payload": {
                "channel": run.channel,
                "category": run.classification.category if run.classification else None,
                "fields": run.extraction.fields if run.extraction else {},
                "confidence": run.classification.confidence if run.classification else None,
            },
            "latency_ms": latency_ms,
            "simulated": True,
        }

        if fail:
            record["delivered"] = False
            record["error"] = "simulated delivery failure"
            self.deliveries.append(record)
            return DeliveryResult(
                delivered=False,
                destination=dest,
                message="Simulated delivery failure; message moved to DLQ.",
                simulated=True,
            )

        # Test-only forced failure path (fail_next countdown).
        if self.fail_next > 0:
            self.fail_next -= 1
            record["delivered"] = False
            record["error"] = "forced test failure"
            self.deliveries.append(record)
            return DeliveryResult(
                delivered=False,
                destination=dest,
                message="Forced test failure.",
                simulated=True,
            )

        record["delivered"] = True
        self.deliveries.append(record)
        return DeliveryResult(
            delivered=True,
            destination=dest,
            message=f"Delivered to simulated CRM at {dest} in {latency_ms} ms.",
            simulated=True,
        )
