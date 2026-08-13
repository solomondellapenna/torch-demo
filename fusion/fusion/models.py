from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


INTERNAL_SOURCES = frozenset({"source_a", "source_b"})
OSINT_SOURCES = frozenset({"source_c"})

STATUS_QUARANTINED = "quarantined"
STATUS_PENDING_REVIEW = "pending_review"
STATUS_PROMOTED = "promoted"


@dataclass
class SourceRef:
    source_name: str
    source_record_id: str

    def as_dict(self) -> dict[str, str]:
        return {"source_name": self.source_name, "source_record_id": self.source_record_id}


@dataclass
class RawRecord:
    source_name: str
    source_record_id: str
    content_type: str
    collected_at: str
    payload: dict[str, Any]


@dataclass
class Candidate:
    source_name: str
    source_record_id: str
    entity: str | None = None
    event_type: str | None = None
    location: str | None = None
    timestamp: datetime | None = None
    description: str = ""
    extras: dict[str, Any] = field(default_factory=dict)
    quarantine_reason: str | None = None
    audit: list[dict[str, Any]] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return self.quarantine_reason is None


@dataclass
class Event:
    id: str
    entity: str | None
    event_type: str | None
    location: str | None
    timestamp: datetime | None
    description: str
    extras: dict[str, Any]
    sources: list[SourceRef]
    status: str
    quarantine_reason: str | None = None
    audit: list[dict[str, Any]] = field(default_factory=list)

    def as_api_dict(self) -> dict[str, Any]:
        ts = None
        if self.timestamp is not None:
            ts = self.timestamp.strftime("%Y-%m-%dT%H:%M:%SZ")
        body: dict[str, Any] = {
            "id": self.id,
            "entity": self.entity,
            "event_type": self.event_type,
            "location": self.location,
            "timestamp": ts,
            "description": self.description,
            "sources": [s.as_dict() for s in sorted(self.sources, key=lambda s: (s.source_name, s.source_record_id))],
            "status": self.status,
        }
        if self.extras:
            body["extras"] = self.extras
        if self.quarantine_reason:
            body["quarantine_reason"] = self.quarantine_reason
        return body
