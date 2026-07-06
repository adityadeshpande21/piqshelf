import pytest

from photomanager.printing import templates


def test_a4_templates_load() -> None:
    a4_templates = templates.templates_for("A4")
    assert len(a4_templates) >= 8
    ids = {t.id for t in a4_templates}
    assert {"a4-1-full", "a4-2-stack", "a4-4-grid"} <= ids


def test_every_slot_count_1_to_8_is_covered() -> None:
    counts = {len(t.slots) for t in templates.templates_for("A4")}
    assert set(range(1, 9)) <= counts


def test_get_template_by_id() -> None:
    template = templates.get_template("a4-4-grid")
    assert len(template.slots) == 4
    assert template.paper_size == "A4"


def test_get_unknown_template_raises() -> None:
    with pytest.raises(ValueError):
        templates.get_template("does-not-exist")


def test_all_shipped_slots_are_within_paper_bounds() -> None:
    paper_w, paper_h = templates.PAPER_SIZES_MM["A4"]
    for template in templates.templates_for("A4"):
        for slot in template.slots:
            assert slot.x >= 0
            assert slot.y >= 0
            assert slot.x + slot.w <= paper_w
            assert slot.y + slot.h <= paper_h
