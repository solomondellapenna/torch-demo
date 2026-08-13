from __future__ import annotations

import csv
import io
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from fusion.models import Candidate, RawRecord

ENTITIES = ("alpha", "bravo", "charlie", "delta", "echo", "foxtrot")
EVENT_TYPES = ("movement", "signal", "alert", "coordination")
TZINFOS = {
    "EST": timezone(timedelta(hours=-5)),
    "EDT": timezone(timedelta(hours=-4)),
    "CST": timezone(timedelta(hours=-6)),
    "CDT": timezone(timedelta(hours=-5)),
    "MST": timezone(timedelta(hours=-7)),
    "MDT": timezone(timedelta(hours=-6)),
    "PST": timezone(timedelta(hours=-8)),
    "PDT": timezone(timedelta(hours=-7)),
    "UTC": timezone.utc,
    "GMT": timezone.utc,
    "Z": timezone.utc,
}

_REGION_RE = re.compile(r"\bregion\s+([A-Za-z])\b", re.IGNORECASE)
_NEAR_REGION_RE = re.compile(r"\bnear\s+region\s+([A-Za-z])\b", re.IGNORECASE)
_TZ_TAIL = re.compile(r"^(.*)\s+([A-Za-z]{1,5})$")
_ISO_FORMATS = (
    "%Y-%m-%dT%H:%M:%SZ",
    "%Y-%m-%dT%H:%M:%S.%fZ",
    "%Y-%m-%dT%H:%M:%S%z",
    "%Y-%m-%dT%H:%M:%S.%f%z",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M:%S%z",
)


def parse_timestamp(value: Any) -> datetime | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    tz = timezone.utc
    match = _TZ_TAIL.match(text)
    if match and match.group(2).upper() in TZINFOS:
        text = match.group(1).strip()
        tz = TZINFOS[match.group(2).upper()]
    if text.endswith("Z"):
        text_try = text[:-1] + "+0000"
        for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S.%f%z"):
            try:
                return datetime.strptime(text_try, fmt).astimezone(timezone.utc)
            except ValueError:
                continue
    for fmt in _ISO_FORMATS:
        try:
            parsed = datetime.strptime(text, fmt)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=tz)
            return parsed.astimezone(timezone.utc)
        except ValueError:
            continue
    return None


def _first(*values: Any) -> Any:
    for value in values:
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        return value
    return None


def _extract_entities(text: str) -> list[str]:
    found: list[str] = []
    lower = text.lower()
    for name in ENTITIES:
        if re.search(rf"\b{name}\b", lower):
            found.append(name)
    return found


def _extract_event_type(text: str, fallback: str | None = None) -> str | None:
    lower = text.lower()
    for name in EVENT_TYPES:
        if name in lower:
            return name
    return fallback


def _extract_location(text: str, fallback: str | None = None) -> str | None:
    match = _NEAR_REGION_RE.search(text) or _REGION_RE.search(text)
    if match:
        return match.group(1).upper()
    if fallback:
        return str(fallback).strip().upper()
    return None


def _payload_as_dict(raw: RawRecord) -> dict[str, Any]:
    payload = raw.payload
    if isinstance(payload, dict):
        return payload
    if isinstance(payload, str):
        text = payload.strip()
        if not text:
            return {}
        try:
            decoded = json.loads(text)
            if isinstance(decoded, dict):
                return decoded
        except json.JSONDecodeError:
            pass
        if "," in text and "\n" not in text:
            reader = csv.DictReader(io.StringIO("event_id,entity_name,type,region,time\n" + text))
            row = next(reader, None)
            return dict(row) if row else {"raw": text}
        return {"text": text}
    return {}


def normalize(raw: RawRecord) -> list[Candidate]:
    """Map one source envelope into one or more candidates. Does not drop extras."""
    payload = _payload_as_dict(raw)
    extras = dict(payload)

    if raw.source_name == "source_a":
        return [_normalize_source_a(raw, payload, extras)]
    if raw.source_name == "source_b":
        return [_normalize_source_b(raw, payload, extras)]
    if raw.source_name == "source_c":
        return _normalize_source_c(raw, payload, extras)
    return [_normalize_generic(raw, payload, extras)]


def _base_candidate(raw: RawRecord, extras: dict[str, Any]) -> Candidate:
    return Candidate(
        source_name=raw.source_name,
        source_record_id=raw.source_record_id,
        extras={k: v for k, v in extras.items() if k not in {
            "id", "entity", "event", "location", "timestamp",
            "event_id", "entity_name", "type", "region", "time",
            "identifier", "text",
        } and v is not None},
        audit=[{"action": "normalized", "source_name": raw.source_name, "source_record_id": raw.source_record_id}],
    )


def _normalize_source_a(raw: RawRecord, payload: dict[str, Any], extras: dict[str, Any]) -> Candidate:
    cand = _base_candidate(raw, extras)
    cand.entity = _clean_entity(_first(payload.get("entity")))
    cand.event_type = _clean_event(_first(payload.get("event"), payload.get("event_type")))
    cand.location = _clean_location(_first(payload.get("location")))
    cand.timestamp = parse_timestamp(payload.get("timestamp"))
    cand.description = ""
    if cand.timestamp is None and payload.get("timestamp") not in (None, ""):
        cand.quarantine_reason = "unparseable_timestamp"
        cand.audit.append({"action": "quarantined:unparseable_timestamp"})
    return cand


def _normalize_source_b(raw: RawRecord, payload: dict[str, Any], extras: dict[str, Any]) -> Candidate:
    cand = _base_candidate(raw, extras)
    cand.entity = _clean_entity(_first(payload.get("entity_name"), payload.get("entity")))
    cand.event_type = _clean_event(_first(payload.get("type"), payload.get("event_type")))
    cand.location = _clean_location(_first(payload.get("region"), payload.get("location")))
    cand.timestamp = parse_timestamp(_first(payload.get("time"), payload.get("timestamp")))
    cand.description = ""
    if cand.timestamp is None and _first(payload.get("time"), payload.get("timestamp")) not in (None, ""):
        cand.quarantine_reason = "unparseable_timestamp"
        cand.audit.append({"action": "quarantined:unparseable_timestamp"})
    return cand


def _normalize_source_c(raw: RawRecord, payload: dict[str, Any], extras: dict[str, Any]) -> list[Candidate]:
    text = str(payload.get("text") or "")
    entities = _extract_entities(text)
    event_type = _extract_event_type(text)
    location = _extract_location(text)
    timestamp = parse_timestamp(payload.get("time") or payload.get("timestamp"))
    extras_keep = {k: v for k, v in payload.items() if k not in {"identifier", "text", "time"} and v is not None}

    if not entities:
        cand = _base_candidate(raw, extras)
        cand.event_type = event_type
        cand.location = location or "unknown"
        cand.timestamp = timestamp
        cand.description = text
        cand.extras = extras_keep
        return [cand]

    candidates: list[Candidate] = []
    for entity in entities:
        cand = _base_candidate(raw, extras)
        cand.entity = entity
        cand.event_type = event_type
        cand.location = location or "unknown"
        cand.timestamp = timestamp
        cand.description = text
        cand.extras = extras_keep
        if len(entities) > 1:
            cand.audit.append({"action": "fanout_entity", "entity": entity, "all_entities": entities})
        candidates.append(cand)
    return candidates


def _normalize_generic(raw: RawRecord, payload: dict[str, Any], extras: dict[str, Any]) -> Candidate:
    """Source D and unknown feeds: best-effort field mapping, extras preserved."""
    cand = _base_candidate(raw, extras)
    text = str(_first(payload.get("text"), payload.get("description"), "") or "")
    cand.entity = _clean_entity(_first(payload.get("entity"), payload.get("entity_name")))
    if not cand.entity and text:
        found = _extract_entities(text)
        cand.entity = found[0] if found else None
    cand.event_type = _clean_event(_first(payload.get("event_type"), payload.get("event"), payload.get("type")))
    if not cand.event_type and text:
        cand.event_type = _extract_event_type(text)
    cand.location = _clean_location(_first(payload.get("location"), payload.get("region")))
    if not cand.location and text:
        cand.location = _extract_location(text) or "unknown"
    cand.timestamp = parse_timestamp(_first(payload.get("timestamp"), payload.get("time")))
    cand.description = text
    return cand


def _clean_entity(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip().lower()
    return text or None


def _clean_event(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip().lower()
    return text or None


def _clean_location(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip().upper()
    return text or None
