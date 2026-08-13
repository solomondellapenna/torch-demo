from __future__ import annotations

from fusion.fuse import fuse
from fusion.models import Event, RawRecord
from fusion.normalize import normalize
from fusion.policy import assign_status
from fusion.validate import validate


def run(records: list[RawRecord], autopromote: bool | None = None) -> list[Event]:
    """Pull → Map(normalize) → Partition(validate) → Reduce(fuse) → Assign(workflow)."""
    candidates = []
    for raw in records:
        for cand in normalize(raw):
            candidates.append(validate(cand))
    events = fuse(candidates)
    return [assign_status(event, autopromote=autopromote) for event in events]
