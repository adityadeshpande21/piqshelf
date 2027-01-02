import threading
from datetime import UTC, datetime
from pathlib import Path

from photomanager.domain.entities import Photo, Placement, PrintAlbum, PrintPage
from photomanager.domain.enums import FitMode, JobKind, JobState, PhotoStatus
from photomanager.domain.jobs import JobProgress
from photomanager.printing.renderer import render_print_album

FIXTURES = Path(__file__).parent.parent / "fixtures"


def _photo(photo_id: int, path: Path) -> Photo:
    filesize = path.stat().st_size if path.exists() else 0
    return Photo(
        id=photo_id, content_hash=f"hash{photo_id}", path=path, filename=path.name,
        mtime=1700000000, filesize=filesize, status=PhotoStatus.INDEXED,
        width=1600, height=1200,
    )


def _run(print_album, pages, placements_by_page, photos_by_id, out_path) -> JobProgress:
    progress = JobProgress(kind=JobKind.RENDER, state=JobState.RUNNING)
    pause_event = threading.Event()
    pause_event.set()
    render_print_album(print_album, pages, placements_by_page, photos_by_id, out_path, progress, pause_event)
    return progress


def test_render_single_page_produces_a_valid_pdf(tmp_path: Path) -> None:
    now = datetime.now(tz=UTC)
    print_album = PrintAlbum(
        id=1, name="Book", source_album_id=None, paper_size="A4",
        cut_guides=False, created_at=now, updated_at=now,
    )
    page = PrintPage(id=1, print_album_id=1, position=0, template_id="a4-1-full")
    photo_path = FIXTURES / "photo1.jpg"
    placement = Placement(id=1, page_id=1, slot_index=0, photo_id=1, fit_mode=FitMode.FILL)

    out_path = tmp_path / "book.pdf"
    progress = _run(
        print_album, [page], {page.id: [placement]}, {1: _photo(1, photo_path)}, out_path
    )

    assert out_path.exists()
    assert out_path.read_bytes().startswith(b"%PDF")
    assert progress.done == 1
    assert progress.total == 1


def test_render_multi_page_counts_pages(tmp_path: Path) -> None:
    now = datetime.now(tz=UTC)
    print_album = PrintAlbum(
        id=1, name="Book", source_album_id=None, paper_size="A4",
        cut_guides=False, created_at=now, updated_at=now,
    )
    page1 = PrintPage(id=1, print_album_id=1, position=0, template_id="a4-1-full")
    page2 = PrintPage(id=2, print_album_id=1, position=1, template_id="a4-2-stack")
    photo_path = FIXTURES / "photo2.jpg"
    placements_by_page = {
        page1.id: [Placement(id=1, page_id=1, slot_index=0, photo_id=1)],
        page2.id: [Placement(id=2, page_id=2, slot_index=0, photo_id=1)],
    }

    out_path = tmp_path / "book.pdf"
    progress = _run(
        print_album, [page1, page2], placements_by_page, {1: _photo(1, photo_path)}, out_path
    )

    assert out_path.exists()
    assert progress.done == 2
    assert progress.total == 2
    # 2 pages worth of content should be noticeably larger than a fresh empty PDF.
    assert out_path.stat().st_size > 1000


def test_render_leaves_empty_slots_blank_when_unplaced(tmp_path: Path) -> None:
    now = datetime.now(tz=UTC)
    print_album = PrintAlbum(
        id=1, name="Book", source_album_id=None, paper_size="A4",
        cut_guides=False, created_at=now, updated_at=now,
    )
    page = PrintPage(id=1, print_album_id=1, position=0, template_id="a4-4-grid")

    out_path = tmp_path / "book.pdf"
    # No placements at all -- every slot on the page is empty.
    progress = _run(print_album, [page], {}, {}, out_path)

    assert out_path.exists()
    assert progress.done == 1


def test_render_with_border_produces_a_valid_pdf(tmp_path: Path) -> None:
    now = datetime.now(tz=UTC)
    print_album = PrintAlbum(
        id=1, name="Book", source_album_id=None, paper_size="A4",
        cut_guides=False, created_at=now, updated_at=now,
        border_width_mm=3.0, border_color="#112233",
    )
    page = PrintPage(id=1, print_album_id=1, position=0, template_id="a4-4-grid")
    photo_path = FIXTURES / "photo1.jpg"
    placement = Placement(id=1, page_id=1, slot_index=0, photo_id=1)

    out_path = tmp_path / "book.pdf"
    progress = _run(
        print_album, [page], {page.id: [placement]}, {1: _photo(1, photo_path)}, out_path
    )

    assert out_path.exists()
    assert out_path.read_bytes().startswith(b"%PDF")
    assert progress.done == 1


def test_render_skips_missing_photo_file(tmp_path: Path) -> None:
    now = datetime.now(tz=UTC)
    print_album = PrintAlbum(
        id=1, name="Book", source_album_id=None, paper_size="A4",
        cut_guides=False, created_at=now, updated_at=now,
    )
    page = PrintPage(id=1, print_album_id=1, position=0, template_id="a4-1-full")
    missing_photo = _photo(1, tmp_path / "does-not-exist.jpg")
    placement = Placement(id=1, page_id=1, slot_index=0, photo_id=1)

    out_path = tmp_path / "book.pdf"
    progress = _run(
        print_album, [page], {page.id: [placement]}, {1: missing_photo}, out_path
    )

    # A missing file must not crash the render -- the slot just renders blank.
    assert out_path.exists()
    assert progress.done == 1
