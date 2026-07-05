from datetime import datetime, timezone
from pathlib import Path

from photomanager.data.album_repository import AlbumRepository
from photomanager.data.connection import get_write_connection
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.schema import ensure_schema
from photomanager.domain.entities import Photo
from photomanager.domain.enums import PhotoStatus
from photomanager.search.filters import Page


def make_db(tmp_path: Path):
    conn = get_write_connection(tmp_path / "test.db")
    ensure_schema(conn)
    return conn


def insert_photo(repo: PhotoRepository, content_hash: str) -> int:
    return repo.upsert(Photo(
        id=0, content_hash=content_hash,
        path=Path(f"/tmp/{content_hash}.jpg"), filename=f"{content_hash}.jpg",
        mtime=1700000000, filesize=1024, status=PhotoStatus.INDEXED,
        taken_at=datetime(2023, 1, 1, tzinfo=timezone.utc),
    ))


def test_create_and_list(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    album_repo = AlbumRepository(conn)
    album = album_repo.create("Holidays")
    albums = album_repo.list_all()
    assert any(a.name == "Holidays" for a, _ in albums)
    assert album.id > 0


def test_rename(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    album_repo = AlbumRepository(conn)
    album = album_repo.create("Old Name")
    album_repo.rename(album.id, "New Name")
    assert album_repo.get(album.id).name == "New Name"  # type: ignore[union-attr]


def test_delete_album_does_not_touch_photos(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    repo = PhotoRepository(conn)
    album_repo = AlbumRepository(conn)

    photo_id = insert_photo(repo, "h1")
    album = album_repo.create("Temporary")
    album_repo.add_photo(album.id, photo_id)

    # Delete album — photo must still exist
    album_repo.delete(album.id)
    assert repo.get(photo_id) is not None
    assert album_repo.get(album.id) is None


def test_add_remove_photo(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    repo = PhotoRepository(conn)
    album_repo = AlbumRepository(conn)

    photo_id = insert_photo(repo, "h2")
    album = album_repo.create("Favorites")
    album_repo.add_photo(album.id, photo_id)
    assert album_repo.count_in(album.id) == 1

    album_repo.remove_photo(album.id, photo_id)
    assert album_repo.count_in(album.id) == 0


def test_photos_in(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    repo = PhotoRepository(conn)
    album_repo = AlbumRepository(conn)

    ids = [insert_photo(repo, f"h{i}") for i in range(5)]
    album = album_repo.create("Summer")
    for pid in ids:
        album_repo.add_photo(album.id, pid)

    photos = album_repo.photos_in(album.id, Page(limit=10))
    assert len(photos) == 5


def test_albums_for_photo(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    repo = PhotoRepository(conn)
    album_repo = AlbumRepository(conn)

    photo_id = insert_photo(repo, "hx")
    a1 = album_repo.create("A")
    a2 = album_repo.create("B")
    album_repo.add_photo(a1.id, photo_id)
    album_repo.add_photo(a2.id, photo_id)

    albums = album_repo.albums_for_photo(photo_id)
    assert {a.name for a in albums} == {"A", "B"}
