from photomanager.printing.renderer import _hex_to_rgb01, _inset_slot
from photomanager.printing.templates import SlotRect


def test_hex_to_rgb01() -> None:
    assert _hex_to_rgb01("#FFFFFF") == (1.0, 1.0, 1.0)
    assert _hex_to_rgb01("#000000") == (0.0, 0.0, 0.0)
    assert _hex_to_rgb01("#FF8000") == (1.0, 128 / 255, 0.0)


def test_inset_slot_zero_border_is_a_noop() -> None:
    slot = SlotRect(x=10, y=10, w=90, h=60)
    assert _inset_slot(slot, 0.0) == slot


def test_inset_slot_shrinks_on_every_side() -> None:
    slot = SlotRect(x=10, y=10, w=90, h=60)
    inset = _inset_slot(slot, 2.0)
    assert inset.x == 12
    assert inset.y == 12
    assert inset.w == 86
    assert inset.h == 56


def test_inset_slot_never_goes_non_positive() -> None:
    slot = SlotRect(x=10, y=10, w=4, h=4)
    inset = _inset_slot(slot, 10.0)  # border wider than the whole slot
    assert inset.w > 0
    assert inset.h > 0
