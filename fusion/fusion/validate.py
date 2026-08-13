from __future__ import annotations

from fusion.models import Candidate


def validate(candidate: Candidate) -> Candidate:
    """Fail closed: any missing required field quarantines the candidate."""
    if candidate.quarantine_reason:
        return candidate
    if not candidate.entity:
        candidate.quarantine_reason = "missing_entity"
        candidate.audit.append({"action": "quarantined:missing_entity"})
        return candidate
    if not candidate.event_type:
        candidate.quarantine_reason = "missing_event_type"
        candidate.audit.append({"action": "quarantined:missing_event_type"})
        return candidate
    if not candidate.location:
        candidate.quarantine_reason = "missing_location"
        candidate.audit.append({"action": "quarantined:missing_location"})
        return candidate
    if candidate.timestamp is None:
        candidate.quarantine_reason = "unparseable_timestamp"
        candidate.audit.append({"action": "quarantined:unparseable_timestamp"})
        return candidate
    candidate.audit.append({"action": "validated"})
    return candidate
