import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from photomanager.data.connection import get_write_connection
from photomanager.data.photo_repository import FilterSet, Page, PhotoRepository
from photomanager.data.schema import ensure_schema
from photomanager.domain.entities import Photo
from photomanager.domain.enums import PhotoStatus


def make_repo(tmp_path: Path) -> tuple[PhotoRepository, sqlite3.Connection]:
    db = tmp_path / "test.db"
    conn = get_write_connection(db)
    ensure_schema(conn)
    return PhotoRepository(conn), conn


def make_photo(path: Path, content_hash: str = "abc123") -> Photo:
    return Photo(
        id=0,
        content_hash=content_hash,
        path=path,
        filename=path.name,
        mtime=1700000000,
        filesize=1024,
        status=PhotoStatus.INDEXED,
        taken_at=datetime(2023, 6, 15, 12, 0, tzinfo=timezone.utc),
    )


def test_upsert_and_get(tmp_path: Path) -> None:
    repo, _ = make_repo(tmp_path)
    photo = make_photo(tmp_path / "a.jpg")
    photo_id = repo.upsert(photo)
    assert photo_id > 0

    fetched = repo.get(photo_id)
    assert fetched is not None
    assert fetched.content_hash == "abc123"
    assert fetched.status == PhotoStatus.INDEXED


def test_by_hash(tmp_path: Path) -> None:
    repo, _ = make_repo(tmp_path)
    repo.upsert(make_photo(tmp_path / "a.jpg", content_hash="hashxyz"))
    found = repo.by_hash("hashxyz")
    assert found is not None
    assert found.filename == "a.jpg"

    not_found = repo.by_hash("nonexistent")
    assert not_found is None


def test_upsert_updates_existing(tmp_path: Path) -> None:
    repo, _ = make_repo(tmp_path)
    photo = make_photo(tmp_path / "a.jpg")
    id1 = repo.upsert(photo)

    photo.path = tmp_path / "b.jpg"
    photo.filename = "b.jpg"
    id2 = repo.upsert(photo)

    assert id1 == id2
    fetched = repo.get(id1)
    assert fetched is not None
    assert fetched.filename == "b.jpg"


def test_set_status(tmp_path: Path) -> None:
    repo, _ = make_repo(tmp_path)
    photo_id = repo.upsert(make_photo(tmp_path / "a.jpg"))
    repo.set_status(photo_id, PhotoStatus.MISSING)
    assert repo.get(photo_id).status == PhotoStatus.MISSING  # type: ignore[union-attr]


def test_set_favorite(tmp_path: Path) -> None:
    repo, _ = make_repo(tmp_path)
    photo_id = repo.upsert(make_photo(tmp_path / "a.jpg"))
    assert not repo.get(photo_id).favorite  # type: ignore[union-attr]
    repo.set_favorite(photo_id, True)
    assert repo.get(photo_id).favorite  # type: ignore[union-attr]


def test_query_and_count(tmp_path: Path) -> None:
    repo, _ = make_repo(tmp_path)
    for i in range(3):
        repo.upsert(make_photo(tmp_path / f"{i}.jpg", content_hash=f"hash{i}"))

    photos, total = repo.query(FilterSet(), Page()), repo.count(FilterSet())
    assert total == 3
    assert len(photos) == 3


def test_duplicates(tmp_path: Path) -> None:
    repo, conn = make_repo(tmp_path)
    # Two rows with same content_hash is prevented by UNIQUE constraint;
    # duplicates() targets same hash at different logical states — not possible in current schema
    # Test that duplicates() returns empty for unique photos
    repo.upsert(make_photo(tmp_path / "a.jpg", "hash1"))
    repo.upsert(make_photo(tmp_path / "b.jpg", "hash2"))
    assert repo.duplicates() == []


def test_app_state(tmp_path: Path) -> None:
    repo, _ = make_repo(tmp_path)
    assert repo.get_app_state("mykey") is None
    repo.set_app_state("mykey", "myvalue")
    assert repo.get_app_state("mykey") == "myvalue"
    repo.set_app_state("mykey", "updated")
    assert repo.get_app_state("mykey") == "updated"
