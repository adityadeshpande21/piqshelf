from datetime import UTC, datetime
from pathlib import Path

from photomanager.data.album_repository import AlbumRepository
from photomanager.data.connection import get_write_connection
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.print_repository import PrintAlbumRepository
from photomanager.data.schema import ensure_schema
from photomanager.domain.entities import Photo
from photomanager.domain.enums import FitMode, PhotoStatus


def make_db(tmp_path: Path):
    conn = get_write_connection(tmp_path / "test.db")
    ensure_schema(conn)
    return conn


def insert_photo(repo: PhotoRepository, content_hash: str) -> int:
    return repo.upsert(Photo(
        id=0, content_hash=content_hash,
        path=Path(f"/tmp/{content_hash}.jpg"), filename=f"{content_hash}.jpg",
        mtime=1700000000, filesize=1024, status=PhotoStatus.INDEXED,
        taken_at=datetime(2023, 1, 1, tzinfo=UTC),
    ))


def test_create_and_list(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    album_repo = AlbumRepository(conn)
    print_repo = PrintAlbumRepository(conn)

    album = album_repo.create("Anniversary")
    print_album = print_repo.create("Anniversary Book", album.id, "A4")

    print_albums = print_repo.list_all()
    assert any(pa.name == "Anniversary Book" for pa, _ in print_albums)
    assert print_album.paper_size == "A4"
    assert print_album.source_album_id == album.id
    assert print_album.cut_guides is False
    assert print_album.border_width_mm == 0.0
    assert print_album.border_color == "#FFFFFF"


def test_set_border(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    print_repo = PrintAlbumRepository(conn)
    print_album = print_repo.create("Book", None, "A4")

    print_repo.set_border(print_album.id, 3.5, "#112233")

    reloaded = print_repo.get(print_album.id)
    assert reloaded.border_width_mm == 3.5  # type: ignore[union-attr]
    assert reloaded.border_color == "#112233"  # type: ignore[union-attr]


def test_rename(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    print_repo = PrintAlbumRepository(conn)
    print_album = print_repo.create("Old Name", None, "A4")
    print_repo.rename(print_album.id, "New Name")
    assert print_repo.get(print_album.id).name == "New Name"  # type: ignore[union-attr]


def test_delete_print_album_cascades_pages_and_placements_but_not_photos_or_album(
    tmp_path: Path,
) -> None:
    conn = make_db(tmp_path)
    repo = PhotoRepository(conn)
    album_repo = AlbumRepository(conn)
    print_repo = PrintAlbumRepository(conn)

    photo_id = insert_photo(repo, "h1")
    album = album_repo.create("Source Album")
    album_repo.add_photo(album.id, photo_id)

    print_album = print_repo.create("Book", album.id, "A4")
    page = print_repo.add_page(print_album.id, "a4-1-full")
    placement = print_repo.add_placement(page.id, 0, photo_id)

    print_repo.delete(print_album.id)

    assert print_repo.get(print_album.id) is None
    assert print_repo.get_page(page.id) is None
    assert print_repo.placements_for(page.id) == []
    # Cascade must stop at print_* tables -- the photo and source album survive.
    assert repo.get(photo_id) is not None
    assert album_repo.get(album.id) is not None
    assert placement.photo_id == photo_id  # sanity: placement really referenced the photo


def test_source_album_delete_sets_null_but_keeps_print_album(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    album_repo = AlbumRepository(conn)
    print_repo = PrintAlbumRepository(conn)

    album = album_repo.create("Temp Source")
    print_album = print_repo.create("Book", album.id, "A4")

    album_repo.delete(album.id)

    reloaded = print_repo.get(print_album.id)
    assert reloaded is not None
    assert reloaded.source_album_id is None


def test_add_and_list_pages(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    print_repo = PrintAlbumRepository(conn)
    print_album = print_repo.create("Book", None, "A4")

    page1 = print_repo.add_page(print_album.id, "a4-1-full")
    page2 = print_repo.add_page(print_album.id, "a4-2-stack")

    pages = print_repo.pages_for(print_album.id)
    assert [p.id for p in pages] == [page1.id, page2.id]
    assert pages[0].position == 0
    assert pages[1].position == 1


def test_placement_lifecycle(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    repo = PhotoRepository(conn)
    print_repo = PrintAlbumRepository(conn)

    photo_id = insert_photo(repo, "hp")
    print_album = print_repo.create("Book", None, "A4")
    page = print_repo.add_page(print_album.id, "a4-1-full")

    placement = print_repo.add_placement(page.id, 0, photo_id)
    assert placement.fit_mode == FitMode.FILL
    assert placement.pan_x == 0.5

    print_repo.update_placement(placement.id, fit_mode=FitMode.FIT, zoom=2.0)
    updated = print_repo.placements_for(page.id)[0]
    assert updated.fit_mode == FitMode.FIT
    assert updated.zoom == 2.0

    print_repo.delete_placement(placement.id)
    assert print_repo.placements_for(page.id) == []
    # Deleting a placement never touches the underlying photo.
    assert repo.get(photo_id) is not None


def test_update_placement_slot_index(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    repo = PhotoRepository(conn)
    print_repo = PrintAlbumRepository(conn)

    photo_id = insert_photo(repo, "hs")
    print_album = print_repo.create("Book", None, "A4")
    page = print_repo.add_page(print_album.id, "a4-2-stack")
    placement = print_repo.add_placement(page.id, 0, photo_id)

    print_repo.update_placement(placement.id, slot_index=1)
    updated = print_repo.placements_for(page.id)[0]
    assert updated.slot_index == 1


def test_set_page_template(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    print_repo = PrintAlbumRepository(conn)
    print_album = print_repo.create("Book", None, "A4")
    page = print_repo.add_page(print_album.id, "a4-1-full")

    print_repo.set_page_template(page.id, "a4-4-grid")

    assert print_repo.get_page(page.id).template_id == "a4-4-grid"  # type: ignore[union-attr]


def test_reorder_pages(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    print_repo = PrintAlbumRepository(conn)
    print_album = print_repo.create("Book", None, "A4")
    page1 = print_repo.add_page(print_album.id, "a4-1-full")
    page2 = print_repo.add_page(print_album.id, "a4-1-full")
    page3 = print_repo.add_page(print_album.id, "a4-1-full")

    print_repo.reorder_pages(print_album.id, [page3.id, page1.id, page2.id])

    pages = print_repo.pages_for(print_album.id)
    assert [p.id for p in pages] == [page3.id, page1.id, page2.id]
    assert [p.position for p in pages] == [0, 1, 2]


def test_placement_counts_for_album(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    repo = PhotoRepository(conn)
    print_repo = PrintAlbumRepository(conn)

    photo_id = insert_photo(repo, "hc")
    print_album = print_repo.create("Book", None, "A4")
    page1 = print_repo.add_page(print_album.id, "a4-2-stack")
    print_repo.add_placement(page1.id, 0, photo_id)
    print_repo.add_placement(page1.id, 1, photo_id)

    counts = print_repo.placement_counts_for_album(print_album.id)
    assert counts == {photo_id: 2}
