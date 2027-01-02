from __future__ import annotations

from dataclasses import dataclass, replace

from photomanager.domain.entities import Placement
from photomanager.printing.templates import Template


@dataclass(frozen=True)
class ReslotResult:
    kept: list[Placement]
    dropped_ids: list[int]

    @property
    def dropped_count(self) -> int:
        return len(self.dropped_ids)


def reslot_for_new_template(placements: list[Placement], new_template: Template) -> ReslotResult:
    """US-8.8: when a page's template changes, existing placements re-slot
    onto the new template's slots in reading order; whatever doesn't fit is
    dropped (its crop transform is lost -- spec'd behavior).

    Reading order = ascending old slot_index -- the only ordering signal the
    data model has, and templates are authored with slots listed in reading
    order (see printing.templates._load_registry), so old slot_index already
    encodes reading position.

    Callers must persist `kept` in the given (ascending target slot_index)
    order: for any two kept items with target indices i < j, i <= their old
    slot_index and j's old slot_index > i, so writing targets in ascending
    order never collides with a not-yet-updated row under the
    UNIQUE(page_id, slot_index) constraint -- no temp/negative indices needed.
    """
    ordered = sorted(placements, key=lambda p: p.slot_index)
    capacity = len(new_template.slots)

    kept: list[Placement] = []
    dropped_ids: list[int] = []
    for new_index, placement in enumerate(ordered):
        if new_index < capacity:
            kept.append(replace(placement, slot_index=new_index))
        else:
            dropped_ids.append(placement.id)

    return ReslotResult(kept=kept, dropped_ids=dropped_ids)
