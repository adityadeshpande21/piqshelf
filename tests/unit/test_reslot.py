from photomanager.domain.entities import Placement
from photomanager.printing import reslot
from photomanager.printing.templates import get_template


def _placement(placement_id: int, slot_index: int, photo_id: int = 1) -> Placement:
    return Placement(id=placement_id, page_id=1, slot_index=slot_index, photo_id=photo_id)


def test_exact_fit_is_a_noop() -> None:
    template = get_template("a4-4-grid")  # 4 slots
    placements = [_placement(1, 0), _placement(2, 1), _placement(3, 2), _placement(4, 3)]

    result = reslot.reslot_for_new_template(placements, template)

    assert result.dropped_count == 0
    assert [p.slot_index for p in result.kept] == [0, 1, 2, 3]
    assert [p.id for p in result.kept] == [1, 2, 3, 4]


def test_shrink_drops_the_tail() -> None:
    template = get_template("a4-2-stack")  # 2 slots
    placements = [_placement(1, 0), _placement(2, 1), _placement(3, 2), _placement(4, 3)]

    result = reslot.reslot_for_new_template(placements, template)

    assert result.dropped_count == 2
    assert set(result.dropped_ids) == {3, 4}
    assert [p.id for p in result.kept] == [1, 2]
    assert [p.slot_index for p in result.kept] == [0, 1]


def test_grow_collapses_gaps_to_the_front() -> None:
    template = get_template("a4-4-grid")  # 4 slots
    # Only 2 filled, on a page that previously had a bigger template.
    placements = [_placement(1, 0), _placement(2, 2)]

    result = reslot.reslot_for_new_template(placements, template)

    assert result.dropped_count == 0
    assert [p.id for p in result.kept] == [1, 2]
    assert [p.slot_index for p in result.kept] == [0, 1]


def test_gap_preserves_relative_order_when_shrinking() -> None:
    """Placements at old slot_index 0 and 3 on a 4-slot page, shrinking to a
    2-slot template, must become slot_index 0 and 1 -- nothing dropped,
    relative order preserved despite the gap."""
    template = get_template("a4-2-stack")  # 2 slots
    placements = [_placement(1, 0), _placement(2, 3)]

    result = reslot.reslot_for_new_template(placements, template)

    assert result.dropped_count == 0
    assert [p.id for p in result.kept] == [1, 2]
    assert [p.slot_index for p in result.kept] == [0, 1]


def test_kept_placements_preserve_other_fields() -> None:
    template = get_template("a4-1-full")  # 1 slot
    placement = Placement(
        id=1, page_id=1, slot_index=0, photo_id=42, rotation=90, pan_x=0.2, zoom=1.5
    )

    result = reslot.reslot_for_new_template([placement], template)

    assert len(result.kept) == 1
    kept = result.kept[0]
    assert kept.photo_id == 42
    assert kept.rotation == 90
    assert kept.pan_x == 0.2
    assert kept.zoom == 1.5
