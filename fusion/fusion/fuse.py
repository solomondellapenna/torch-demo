from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from fusion.models import Candidate, Event, SourceRef, STATUS_QUARANTINED


def identity_key(entity: str, event_type: str, location: str, timestamp: datetime) -> str:
    ts = timestamp.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    canonical = f"{entity.strip().lower()}|{event_type.strip().lower()}|{location.strip().upper()}|{ts}"
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def quarantine_id(source_name: str, source_record_id: str) -> str:
    canonical = f"quarantine|{source_name}|{source_record_id}"
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def fuse(candidates: list[Candidate]) -> list[Event]:
    """Barrier/reduce: merge candidates that share a logical identity."""
    merged: dict[str, Event] = {}
    order: list[str] = []

    for cand in candidates:
        if not cand.valid:
            event_id = quarantine_id(cand.source_name, cand.source_record_id)
            if event_id in merged:
                _merge_into(merged[event_id], cand)
                continue
            merged[event_id] = _event_from_candidate(event_id, cand, STATUS_QUARANTINED)
            order.append(event_id)
            continue

        assert cand.entity and cand.event_type and cand.location and cand.timestamp
        event_id = identity_key(cand.entity, cand.event_type, cand.location, cand.timestamp)
        if event_id in merged:
            _merge_into(merged[event_id], cand)
            continue
        merged[event_id] = _event_from_candidate(event_id, cand, status="")
        order.append(event_id)

    return [merged[i] for i in order]


def _event_from_candidate(event_id: str, cand: Candidate, status: str) -> Event:
    return Event(
        id=event_id,
        entity=cand.entity,
        event_type=cand.event_type,
        location=cand.location,
        timestamp=cand.timestamp,
        description=cand.description,
        extras=dict(cand.extras),
        sources=[SourceRef(cand.source_name, cand.source_record_id)],
        status=status,
        quarantine_reason=cand.quarantine_reason,
        audit=list(cand.audit) + ([{"action": f"fused:{event_id[:8]}"}] if status != STATUS_QUARANTINED else []),
    )


def _merge_into(event: Event, cand: Candidate) -> None:
    ref = SourceRef(cand.source_name, cand.source_record_id)
    if not any(s.source_name == ref.source_name and s.source_record_id == ref.source_record_id for s in event.sources):
        event.sources.append(ref)
        event.audit.append({
            "action": "fused:merged_with",
            "source_name": cand.source_name,
            "source_record_id": cand.source_record_id,
        })
    if cand.description:
        if not event.description or cand.source_name in {"source_c"}:
            event.description = cand.description
    for key, value in cand.extras.items():
        event.extras.setdefault(key, value)
    event.audit.extend(cand.audit)
