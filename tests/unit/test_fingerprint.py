from datetime import UTC, datetime

from photomanager.domain.entities import Placement, PrintAlbum, PrintPage
from photomanager.domain.enums import FitMode
from photomanager.printing import fingerprint


def _print_album(
    cut_guides: bool = False, border_width_mm: float = 0.0, border_color: str = "#FFFFFF"
) -> PrintAlbum:
    now = datetime.now(tz=UTC)
    return PrintAlbum(
        id=1, name="Book", source_album_id=None, paper_size="A4",
        cut_guides=cut_guides, created_at=now, updated_at=now,
        border_width_mm=border_width_mm, border_color=border_color,
    )


def _page(page_id: int = 1, template_id: str = "a4-1-full", position: int = 0) -> PrintPage:
    return PrintPage(id=page_id, print_album_id=1, position=position, template_id=template_id)


def _placement(**overrides) -> Placement:
    base = dict(id=1, page_id=1, slot_index=0, photo_id=1)
    base.update(overrides)
    return Placement(**base)


def test_deterministic_for_identical_input() -> None:
    album = _print_album()
    page = _page()
    placements = {page.id: [_placement()]}

    a = fingerprint.compute(album, [page], placements)
    b = fingerprint.compute(album, [page], placements)
    assert a == b


def test_changes_when_placement_field_changes() -> None:
    album = _print_album()
    page = _page()

    base = fingerprint.compute(album, [page], {page.id: [_placement()]})
    rotated = fingerprint.compute(album, [page], {page.id: [_placement(rotation=90)]})
    zoomed = fingerprint.compute(album, [page], {page.id: [_placement(zoom=1.5)]})
    fit = fingerprint.compute(album, [page], {page.id: [_placement(fit_mode=FitMode.FIT)]})

    assert len({base, rotated, zoomed, fit}) == 4


def test_changes_when_cut_guides_changes() -> None:
    page = _page()
    placements = {page.id: [_placement()]}

    off = fingerprint.compute(_print_album(cut_guides=False), [page], placements)
    on = fingerprint.compute(_print_album(cut_guides=True), [page], placements)
    assert off != on


def test_changes_when_border_changes() -> None:
    page = _page()
    placements = {page.id: [_placement()]}

    none = fingerprint.compute(_print_album(), [page], placements)
    width = fingerprint.compute(_print_album(border_width_mm=2.0), [page], placements)
    color = fingerprint.compute(
        _print_album(border_width_mm=2.0, border_color="#000000"), [page], placements
    )

    assert len({none, width, color}) == 3


def test_page_order_matters() -> None:
    album = _print_album()
    page_a = _page(page_id=1, template_id="a4-1-full", position=0)
    page_b = _page(page_id=2, template_id="a4-2-stack", position=1)
    placements: dict[int, list[Placement]] = {}

    forward = fingerprint.compute(album, [page_a, page_b], placements)
    backward = fingerprint.compute(album, [page_b, page_a], placements)
    # compute() sorts by position, so passing pages out of order must not matter.
    assert forward == backward
