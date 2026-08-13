from __future__ import annotations

import os

from fusion.models import (
    INTERNAL_SOURCES,
    Event,
    STATUS_PENDING_REVIEW,
    STATUS_PROMOTED,
    STATUS_QUARANTINED,
)

CONFIDENCE_THRESHOLD = 0.5


def assign_status(event: Event, autopromote: bool | None = None) -> Event:
    """Promotion policy. Does not wait on a human.

    - invalid contract → quarantined
    - internally corroborated → promoted
    - OSINT-only, or confidence < 0.5 → pending_review
    """
    if event.quarantine_reason or event.status == STATUS_QUARANTINED:
        event.status = STATUS_QUARANTINED
        return event

    if autopromote is None:
        autopromote = os.environ.get("DEMO_AUTOPROMOTE", "").lower() in {"1", "true", "yes"}

    source_names = {s.source_name for s in event.sources}
    internal = bool(source_names & INTERNAL_SOURCES)
    confidence = event.extras.get("confidence")
    low_confidence = isinstance(confidence, (int, float)) and float(confidence) < CONFIDENCE_THRESHOLD

    if autopromote:
        event.status = STATUS_PROMOTED
        event.audit.append({"action": "assigned:promoted", "reason": "demo_autopromote"})
        return event

    if internal and not low_confidence:
        event.status = STATUS_PROMOTED
        event.audit.append({"action": "assigned:promoted", "reason": "internal_corroboration"})
        return event

    event.status = STATUS_PENDING_REVIEW
    reason = "low_confidence" if low_confidence else "osint_only"
    event.audit.append({"action": "assigned:pending_review", "reason": reason})
    return event
