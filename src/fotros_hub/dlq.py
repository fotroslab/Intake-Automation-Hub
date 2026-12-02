"""Dead-letter queue with one-click replay.

Failed runs are moved here with a reason. Replay re-submits the original input
through the full pipeline and, on success, removes the DLQ entry.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from pydantic import BaseModel, Field

from .models import Channel, Run


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class DLQEntry(BaseModel):
    entry_id: str = Field(default_factory=lambda: str(uuid4()))
    run_id: str
    channel: Channel
    subject: str
    text: str
    metadata: dict = Field(default_factory=dict)
    failure_reason: str
    failed_at: str
    retry_count: int = 0
    replayed: bool = False
    replayed_at: Optional[str] = None


class DeadLetterQueue:
    def __init__(self) -> None:
        self._entries: dict[str, DLQEntry] = {}

    def add(self, run: Run, reason: str) -> DLQEntry:
        entry = DLQEntry(
            run_id=run.run_id,
            channel=run.channel,
            subject=run.subject,
            text=run.text,
            metadata=dict(run.metadata),
            failure_reason=reason,
            failed_at=run.updated_at,
            retry_count=run.retry_count,
        )
        self._entries[entry.entry_id] = entry
        return entry

    def get(self, entry_id: str) -> Optional[DLQEntry]:
        return self._entries.get(entry_id)

    def list(self) -> list[DLQEntry]:
        return list(self._entries.values())

    def mark_replayed(self, entry_id: str) -> Optional[DLQEntry]:
        entry = self._entries.get(entry_id)
        if entry is None:
            return None
        entry.replayed = True
        entry.replayed_at = utc_now()
        return entry

    def remove(self, entry_id: str) -> bool:
        if entry_id in self._entries:
            del self._entries[entry_id]
            return True
        return False
