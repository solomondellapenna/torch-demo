from __future__ import annotations

import csv
import json
import unittest
from pathlib import Path

from fusion.models import RawRecord, STATUS_PENDING_REVIEW, STATUS_PROMOTED, STATUS_QUARANTINED
from fusion.pipeline import run

ROOT = Path(__file__).resolve().parents[2]


def _load_source_a() -> list[RawRecord]:
    payload = json.loads((ROOT / "testdata" / "source_a.json").read_text())
    return [
        RawRecord("source_a", str(row["id"]), "application/json", "2026-01-01T12:00:00Z", row)
        for row in payload
    ]


def _load_source_b() -> list[RawRecord]:
    records = []
    with (ROOT / "testdata" / "source_b.csv").open() as fh:
        for row in csv.DictReader(fh):
            records.append(RawRecord("source_b", str(row["event_id"]), "text/csv", "2026-01-01T12:00:00Z", row))
    return records


def _load_source_c() -> list[RawRecord]:
    payload = json.loads((ROOT / "simulator" / "data.json").read_text())
    return [
        RawRecord("source_c", str(row["identifier"]), "application/json", "2026-01-01T12:00:00Z", row)
        for row in payload
    ]


def _all_records() -> list[RawRecord]:
    return _load_source_a() + _load_source_b() + _load_source_c()


def _by_source_record(events, source_name: str, source_record_id: str):
    return [
        e for e in events
        if any(s.source_name == source_name and s.source_record_id == source_record_id for s in e.sources)
    ]


class AdversarialTests(unittest.TestCase):
    def test_x1_x2_b6_quarantined_not_promoted(self):
        events = run(_all_records())
        promoted_b = {
            s.source_record_id
            for e in events if e.status == STATUS_PROMOTED
            for s in e.sources if s.source_name == "source_b"
        }
        self.assertNotIn("X1", {s.source_record_id for e in events if e.status == STATUS_PROMOTED for s in e.sources})
        self.assertNotIn("X2", {s.source_record_id for e in events if e.status == STATUS_PROMOTED for s in e.sources})
        self.assertNotIn("6", promoted_b)
        x1 = _by_source_record(events, "source_a", "X1")
        x2 = _by_source_record(events, "source_a", "X2")
        b6 = _by_source_record(events, "source_b", "6")
        self.assertTrue(x1 and x1[0].status == STATUS_QUARANTINED and x1[0].quarantine_reason == "missing_entity")
        self.assertTrue(x2 and x2[0].status == STATUS_QUARANTINED and x2[0].quarantine_reason == "unparseable_timestamp")
        self.assertTrue(b6 and b6[0].status == STATUS_QUARANTINED and b6[0].quarantine_reason == "missing_entity")

    def test_b5_est_normalized_and_merged_with_a1(self):
        events = run(_all_records())
        merged = [
            e for e in events
            if e.entity == "alpha" and e.event_type == "movement" and e.location == "A"
            and e.timestamp and e.timestamp.strftime("%Y-%m-%dT%H:%M:%SZ") == "2026-01-01T10:00:00Z"
        ]
        self.assertEqual(len(merged), 1)
        sources = {(s.source_name, s.source_record_id) for s in merged[0].sources}
        self.assertIn(("source_a", "1"), sources)
        self.assertIn(("source_b", "5"), sources)
        self.assertEqual(merged[0].status, STATUS_PROMOTED)

    def test_c8_enriches_b4(self):
        events = run(_all_records())
        merged = [e for e in events if e.entity == "charlie" and e.event_type == "movement" and e.location == "C"]
        self.assertEqual(len(merged), 1)
        sources = {(s.source_name, s.source_record_id) for s in merged[0].sources}
        self.assertIn(("source_b", "4"), sources)
        self.assertIn(("source_c", "8"), sources)
        self.assertIn("charlie", merged[0].description.lower())
        self.assertEqual(merged[0].status, STATUS_PROMOTED)

    def test_c5_fans_out_alpha_and_bravo(self):
        events = run(_all_records())
        c5 = _by_source_record(events, "source_c", "5")
        self.assertEqual({e.entity for e in c5}, {"alpha", "bravo"})
        self.assertTrue(all(e.status == STATUS_PENDING_REVIEW for e in c5))

    def test_c7_schema_drift_and_foxtrot_extracted(self):
        events = run(_all_records())
        c7 = _by_source_record(events, "source_c", "7")
        self.assertEqual(len(c7), 1)
        self.assertEqual(c7[0].entity, "foxtrot")
        self.assertEqual(c7[0].event_type, "alert")
        self.assertEqual(c7[0].location, "F")
        self.assertEqual(c7[0].extras.get("confidence"), 0.42)
        self.assertEqual(c7[0].status, STATUS_PENDING_REVIEW)

    def test_idempotent_second_run_same_ids(self):
        first = run(_all_records())
        second = run(_all_records())
        self.assertEqual([e.id for e in first], [e.id for e in second])
        self.assertEqual([e.status for e in first], [e.status for e in second])

    def test_demo_autopromote_promotes_osint(self):
        events = run(_all_records(), autopromote=True)
        foxtrot = [e for e in events if e.entity == "foxtrot"]
        self.assertTrue(foxtrot and foxtrot[0].status == STATUS_PROMOTED)
        self.assertEqual(len([e for e in events if e.status == STATUS_QUARANTINED]), 3)


if __name__ == "__main__":
    unittest.main()
