"""CSV + JSON audit logging.

Every pipeline event is appended to an audit log. Two formats are kept:
- audit.jsonl : one JSON object per line (machine-readable, complete)
- audit.csv   : flattened key columns (human/spreadsheet readable)
"""

from __future__ import annotations

import csv
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import AuditRecord, Run


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class AuditLogger:
    def __init__(self, directory: str | Path) -> None:
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.jsonl_path = self.dir / "audit.jsonl"
        self.csv_path = self.dir / "audit.csv"
        self._lock = threading.Lock()
        self._csv_header_written = self.csv_path.exists()

    def log(self, record: AuditRecord) -> None:
        entry = record.model_dump()
        entry["timestamp"] = entry["timestamp"] or utc_now()
        line = json.dumps(entry, sort_keys=True)
        with self._lock:
            with open(self.jsonl_path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
            self._append_csv(entry)

    def _append_csv(self, entry: dict[str, Any]) -> None:
        flat = {
            "event_id": entry.get("event_id"),
            "run_id": entry.get("run_id"),
            "stage": entry.get("stage"),
            "status": entry.get("status"),
            "timestamp": entry.get("timestamp"),
            "latency_ms": entry.get("latency_ms"),
            "token_cost_usd": entry.get("token_cost_usd"),
            "detail": json.dumps(entry.get("detail", {}), sort_keys=True),
        }
        fieldnames = list(flat.keys())
        write_header = not self._csv_header_written
        with open(self.csv_path, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            if write_header:
                writer.writeheader()
                self._csv_header_written = True
            writer.writerow(flat)

    def log_run_event(
        self,
        run: Run,
        stage: str,
        status: str,
        *,
        latency_ms: int | None = None,
        token_cost_usd: float | None = None,
        detail: dict[str, Any] | None = None,
    ) -> AuditRecord:
        record = AuditRecord(
            run_id=run.run_id,
            stage=stage,
            status=status,
            latency_ms=latency_ms,
            token_cost_usd=token_cost_usd,
            detail=detail or {},
        )
        self.log(record)
        run.audit_event_ids.append(record.event_id)
        return record
