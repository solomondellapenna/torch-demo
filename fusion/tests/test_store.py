from __future__ import annotations

import sys
import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock

sys.modules.setdefault("psycopg2", MagicMock())
sys.modules.setdefault("psycopg2.extras", MagicMock())

from fusion.models import Event, SourceRef, STATUS_PENDING_REVIEW, STATUS_PROMOTED
from fusion.store import upsert_events


class RecordingCursor:
    def __init__(self, executed: list):
        self.executed = executed

    def execute(self, sql, params=None):
        self.executed.append((" ".join(sql.split()), params))

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class RecordingConn:
    def __init__(self):
        self.executed: list[tuple[str, object]] = []

    def cursor(self):
        return RecordingCursor(self.executed)

    def commit(self):
        pass


def _event(sources: list[SourceRef], status: str = STATUS_PENDING_REVIEW) -> Event:
    return Event(
        id="evt-1",
        entity="alpha",
        event_type="movement",
        location="A",
        timestamp=datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc),
        description="",
        extras={},
        sources=sources,
        status=status,
        audit=[{"action": "test"}],
    )


def _source_statements(conn: RecordingConn) -> list[tuple[str, object]]:
    return [(sql, params) for sql, params in conn.executed if "event_sources" in sql.lower()]


class UpsertSourceAppendTests(unittest.TestCase):
    def test_second_source_appends_without_deleting_existing(self):
        conn = RecordingConn()
        upsert_events(conn, [_event([SourceRef("source_a", "1")])])
        upsert_events(conn, [_event([SourceRef("source_b", "5")], status=STATUS_PROMOTED)])

        source_sql = _source_statements(conn)
        self.assertTrue(source_sql)
        self.assertFalse(any("delete from event_sources" in sql.lower() for sql, _ in source_sql))

        inserts = [(sql, params) for sql, params in source_sql if sql.lower().startswith("insert into event_sources")]
        self.assertEqual(len(inserts), 2)
        self.assertEqual(inserts[0][1], ("evt-1", "source_a", "1"))
        self.assertEqual(inserts[1][1], ("evt-1", "source_b", "5"))
        self.assertTrue(all("on conflict" in sql.lower() and "do nothing" in sql.lower() for sql, _ in inserts))

    def test_replay_of_same_source_is_idempotent(self):
        conn = RecordingConn()
        event = _event([SourceRef("source_a", "1")])
        upsert_events(conn, [event])
        upsert_events(conn, [event])

        inserts = [params for sql, params in _source_statements(conn) if sql.lower().startswith("insert into event_sources")]
        self.assertEqual(inserts, [("evt-1", "source_a", "1"), ("evt-1", "source_a", "1")])
        self.assertFalse(any("delete from event_sources" in sql.lower() for sql, _ in conn.executed))
