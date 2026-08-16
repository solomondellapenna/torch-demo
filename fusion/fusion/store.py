from __future__ import annotations

from typing import Any

import psycopg2
from psycopg2.extras import Json

from fusion.models import Event


def connect(dsn: str):
    return psycopg2.connect(dsn)


def upsert_events(conn, events: list[Event], actor: str = "airflow") -> None:
    with conn.cursor() as cur:
        for event in events:
            ts = event.timestamp
            cur.execute(
                """
                INSERT INTO events (
                    id, entity, event_type, location, timestamp, description,
                    extras, status, quarantine_reason, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, now())
                ON CONFLICT (id) DO UPDATE SET
                    entity = EXCLUDED.entity,
                    event_type = EXCLUDED.event_type,
                    location = EXCLUDED.location,
                    timestamp = EXCLUDED.timestamp,
                    description = EXCLUDED.description,
                    extras = EXCLUDED.extras,
                    status = CASE
                        WHEN events.status = 'promoted' THEN events.status
                        ELSE EXCLUDED.status
                    END,
                    quarantine_reason = EXCLUDED.quarantine_reason,
                    updated_at = now()
                """,
                (
                    event.id,
                    event.entity,
                    event.event_type,
                    event.location,
                    ts,
                    event.description,
                    Json(event.extras),
                    event.status,
                    event.quarantine_reason,
                ),
            )
            # Append provenance across DAG runs. Identity is stable, so a later
            # ingest of the same event from another source must keep both rows.
            for src in event.sources:
                cur.execute(
                    """
                    INSERT INTO event_sources (event_id, source_name, source_record_id)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (event_id, source_name, source_record_id) DO NOTHING
                    """,
                    (event.id, src.source_name, src.source_record_id),
                )
            for entry in event.audit:
                cur.execute(
                    """
                    INSERT INTO audit_log (actor, action, event_id, details)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (actor, entry.get("action", "processed"), event.id, Json(entry)),
                )
    conn.commit()


def insert_ingest_audit(conn, row: dict[str, Any]) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO ingest_audit (source_name, url, status, latency_ms, retry_count, details)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                row.get("source_name"),
                row.get("url"),
                row.get("status"),
                row.get("latency_ms"),
                row.get("retry_count"),
                Json(row),
            ),
        )
    conn.commit()
