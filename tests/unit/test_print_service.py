import shutil
import time
from pathlib import Path

from photomanager.config.settings import Settings
from photomanager.data.connection import get_write_connection
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.print_repository import PrintAlbumRepository
from photomanager.data.schema import ensure_schema
from photomanager.domain.entities import Photo
from photomanager.domain.enums import JobKind, JobState, PhotoStatus
from photomanager.services import print_service
from photomanager.system.job_runner import JobRunner

FIXTURES = Path(__file__).parent.parent / "fixtures"


def make_db(tmp_path: Path):
    conn = get_write_connection(tmp_path / "test.db")
    ensure_schema(conn)
    return conn


def make_settings(tmp_path: Path) -> Settings:
    source = tmp_path / "photos"
    source.mkdir()
    settings = Settings(source_path=source)
    settings.prints_dir.mkdir(parents=True, exist_ok=True)
    return settings


def insert_photo(repo: PhotoRepository, photo_path: Path) -> int:
    return repo.upsert(Photo(
        id=0, content_hash=f"h-{photo_path.name}", path=photo_path, filename=photo_path.name,
        mtime=1700000000, filesize=photo_path.stat().st_size, status=PhotoStatus.INDEXED,
        width=1600, height=1200,
    ))


def test_create_print_album_seeds_one_empty_page(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    print_repo = PrintAlbumRepository(conn)

    print_album = print_service.create_print_album("Book", None, "A4", print_repo)

    pages = print_repo.pages_for(print_album.id)
    assert len(pages) == 1
    assert print_repo.placements_for(pages[0].id) == []


def test_set_border(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    print_repo = PrintAlbumRepository(conn)
    print_album = print_service.create_print_album("Book", None, "A4", print_repo)

    print_service.set_border(print_album.id, 4.0, "#AABBCC", print_repo)

    reloaded = print_repo.get(print_album.id)
    assert reloaded.border_width_mm == 4.0  # type: ignore[union-attr]
    assert reloaded.border_color == "#AABBCC"  # type: ignore[union-attr]


def test_render_runs_as_a_background_job_and_writes_a_pdf(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    print_repo = PrintAlbumRepository(conn)
    photo_repo = PhotoRepository(conn)
    settings = make_settings(tmp_path)
    runner = JobRunner()

    photo_path = settings.source_path / "photo1.jpg"  # type: ignore[operator]
    shutil.copy(FIXTURES / "photo1.jpg", photo_path)
    photo_id = insert_photo(photo_repo, photo_path)

    print_album = print_service.create_print_album("Book", None, "A4", print_repo)
    page = print_repo.pages_for(print_album.id)[0]
    print_service.place(page.id, 0, photo_id, print_repo)

    result = print_service.render(print_album.id, print_repo, photo_repo, settings, runner)
    assert result == print_service.RenderStartResult.STARTED

    deadline = time.monotonic() + 10.0
    while runner.is_running() and time.monotonic() < deadline:
        time.sleep(0.05)

    status = runner.status()
    assert status.kind == JobKind.RENDER
    assert status.state == JobState.DONE

    out_path = settings.prints_dir / f"{print_album.id}.pdf"
    assert out_path.exists()

    reloaded = print_repo.get(print_album.id)
    assert reloaded.render_fingerprint is not None  # type: ignore[union-attr]


def test_render_refuses_to_start_when_another_job_is_running(tmp_path: Path) -> None:
    import threading

    conn = make_db(tmp_path)
    print_repo = PrintAlbumRepository(conn)
    photo_repo = PhotoRepository(conn)
    settings = make_settings(tmp_path)
    runner = JobRunner()

    print_album = print_service.create_print_album("Book", None, "A4", print_repo)

    release = threading.Event()

    def _blocking_job(progress, pause_event) -> None:  # type: ignore[no-untyped-def]
        release.wait(timeout=5.0)

    runner.submit(_blocking_job, JobKind.SCAN)
    result = print_service.render(print_album.id, print_repo, photo_repo, settings, runner)
    release.set()

    assert result == print_service.RenderStartResult.ALREADY_RUNNING


def test_save_pdf_returns_false_when_nothing_rendered_yet(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    ok = print_service.save_pdf(999, tmp_path / "out.pdf", settings)
    assert ok is False


def test_swap_exchanges_photos_and_resets_transforms(tmp_path: Path) -> None:
    from photomanager.domain.enums import FitMode

    conn = make_db(tmp_path)
    repo = PhotoRepository(conn)
    print_repo = PrintAlbumRepository(conn)

    photo_a = insert_photo(repo, FIXTURES / "photo1.jpg")
    photo_b = insert_photo(repo, FIXTURES / "photo2.jpg")
    print_album = print_service.create_print_album("Book", None, "A4", print_repo)
    page = print_repo.pages_for(print_album.id)[0]
    print_repo.set_page_template(page.id, "a4-2-stack")
    placement_a = print_repo.add_placement(page.id, 0, photo_a)
    placement_b = print_repo.add_placement(page.id, 1, photo_b)
    print_repo.update_placement(placement_a.id, rotation=90, zoom=2.0)

    print_service.swap(placement_a, placement_b, print_repo)

    placements = {p.slot_index: p for p in print_repo.placements_for(page.id)}
    assert placements[0].photo_id == photo_b
    assert placements[1].photo_id == photo_a
    assert placements[0].rotation == 0
    assert placements[0].fit_mode == FitMode.FILL
    assert placements[0].zoom == 1.0


def test_move_relocates_and_empties_source_slot(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    repo = PhotoRepository(conn)
    print_repo = PrintAlbumRepository(conn)

    photo_id = insert_photo(repo, FIXTURES / "photo1.jpg")
    print_album = print_service.create_print_album("Book", None, "A4", print_repo)
    page = print_repo.pages_for(print_album.id)[0]
    print_repo.set_page_template(page.id, "a4-2-stack")
    placement = print_repo.add_placement(page.id, 0, photo_id)

    print_service.move(page.id, placement.id, 1, photo_id, print_repo)

    placements = {p.slot_index: p for p in print_repo.placements_for(page.id)}
    assert 0 not in placements
    assert placements[1].photo_id == photo_id


def test_change_page_layout_drops_overflow_and_renumbers(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    repo = PhotoRepository(conn)
    print_repo = PrintAlbumRepository(conn)

    photo_ids = [insert_photo(repo, FIXTURES / f"photo{i}.jpg") for i in (1, 2, 3)]
    print_album = print_service.create_print_album("Book", None, "A4", print_repo)
    page = print_repo.pages_for(print_album.id)[0]
    print_repo.set_page_template(page.id, "a4-4-grid")
    for i, photo_id in enumerate(photo_ids):
        print_repo.add_placement(page.id, i, photo_id)

    result = print_service.change_page_layout(page.id, "a4-2-stack", print_repo)

    assert result.dropped_count == 1
    remaining = print_repo.placements_for(page.id)
    assert len(remaining) == 2
    assert [p.slot_index for p in remaining] == [0, 1]
    assert print_repo.get_page(page.id).template_id == "a4-2-stack"  # type: ignore[union-attr]


def test_duplicate_page_preserves_transforms_and_lands_after_source(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    repo = PhotoRepository(conn)
    print_repo = PrintAlbumRepository(conn)

    photo_id = insert_photo(repo, FIXTURES / "photo1.jpg")
    print_album = print_service.create_print_album("Book", None, "A4", print_repo)
    page1 = print_repo.pages_for(print_album.id)[0]
    print_repo.add_placement(page1.id, 0, photo_id)
    print_repo.update_placement(
        print_repo.placements_for(page1.id)[0].id, rotation=180, zoom=1.7
    )
    page2 = print_repo.add_page(print_album.id, "a4-1-full")  # a page after page1

    new_page = print_service.duplicate_page(page1.id, print_repo)

    pages = print_repo.pages_for(print_album.id)
    assert [p.id for p in pages] == [page1.id, new_page.id, page2.id]
    copied = print_repo.placements_for(new_page.id)
    assert len(copied) == 1
    assert copied[0].photo_id == photo_id
    assert copied[0].rotation == 180
    assert copied[0].zoom == 1.7


def test_delete_page(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    print_repo = PrintAlbumRepository(conn)
    print_album = print_service.create_print_album("Book", None, "A4", print_repo)
    page = print_repo.pages_for(print_album.id)[0]

    print_service.delete_page(page.id, print_repo)

    assert print_repo.get_page(page.id) is None


def test_move_page_noops_at_boundaries(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    print_repo = PrintAlbumRepository(conn)
    print_album = print_service.create_print_album("Book", None, "A4", print_repo)
    page1 = print_repo.pages_for(print_album.id)[0]
    page2 = print_repo.add_page(print_album.id, "a4-1-full")

    print_service.move_page(print_album.id, page1.id, -1, print_repo)
    assert [p.id for p in print_repo.pages_for(print_album.id)] == [page1.id, page2.id]

    print_service.move_page(print_album.id, page2.id, 1, print_repo)
    assert [p.id for p in print_repo.pages_for(print_album.id)] == [page1.id, page2.id]

    print_service.move_page(print_album.id, page1.id, 1, print_repo)
    assert [p.id for p in print_repo.pages_for(print_album.id)] == [page2.id, page1.id]
