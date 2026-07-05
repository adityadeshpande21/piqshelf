from datetime import datetime, timezone
from pathlib import Path

import pytest

from photomanager.data.connection import get_write_connection
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.schema import ensure_schema
from photomanager.data.tag_repository import TagRepository
from photomanager.domain.entities import Photo
from photomanager.domain.enums import PhotoStatus, TagSource


def make_db(tmp_path: Path):
    conn = get_write_connection(tmp_path / "test.db")
    ensure_schema(conn)
    return conn


def insert_photo(repo: PhotoRepository, content_hash: str = "abc") -> int:
    photo = Photo(
        id=0,
        content_hash=content_hash,
        path=Path(f"/tmp/{content_hash}.jpg"),
        filename=f"{content_hash}.jpg",
        mtime=1700000000,
        filesize=1024,
        status=PhotoStatus.INDEXED,
        taken_at=datetime(2023, 1, 1, tzinfo=timezone.utc),
    )
    return repo.upsert(photo)


def test_get_or_create_case_insensitive(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    tag_repo = TagRepository(conn)
    t1 = tag_repo.get_or_create("Beach")
    t2 = tag_repo.get_or_create("beach")
    t3 = tag_repo.get_or_create("BEACH")
    assert t1.id == t2.id == t3.id
    assert t1.name_lower == "beach"


def test_add_and_tags_for(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    repo = PhotoRepository(conn)
    tag_repo = TagRepository(conn)
    photo_id = insert_photo(repo)

    t = tag_repo.get_or_create("sunset")
    tag_repo.add(photo_id, t.id, TagSource.MANUAL)

    tags = tag_repo.tags_for(photo_id)
    assert len(tags) == 1
    assert tags[0].name_lower == "sunset"


def test_remove_tag(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    repo = PhotoRepository(conn)
    tag_repo = TagRepository(conn)
    photo_id = insert_photo(repo)

    t = tag_repo.get_or_create("ocean")
    tag_repo.add(photo_id, t.id, TagSource.MANUAL)
    tag_repo.remove(photo_id, t.id)
    assert tag_repo.tags_for(photo_id) == []


def test_suppress_prevents_readd(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    repo = PhotoRepository(conn)
    tag_repo = TagRepository(conn)
    photo_id = insert_photo(repo)

    t = tag_repo.get_or_create("sky")
    tag_repo.add(photo_id, t.id, TagSource.AUTO)
    tag_repo.remove(photo_id, t.id)
    tag_repo.suppress(photo_id, t.id)

    assert tag_repo.is_suppressed(photo_id, t.id)
    assert not tag_repo.is_suppressed(photo_id, t.id + 99)


def test_source_for(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    repo = PhotoRepository(conn)
    tag_repo = TagRepository(conn)
    photo_id = insert_photo(repo)

    t = tag_repo.get_or_create("mountain")
    tag_repo.add(photo_id, t.id, TagSource.AUTO)
    assert tag_repo.source_for(photo_id, t.id) == TagSource.AUTO


def test_all_tags_counts(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    repo = PhotoRepository(conn)
    tag_repo = TagRepository(conn)
    id1 = insert_photo(repo, "hash1")
    id2 = insert_photo(repo, "hash2")

    t = tag_repo.get_or_create("forest")
    tag_repo.add(id1, t.id)
    tag_repo.add(id2, t.id)

    all_tags = tag_repo.all_tags()
    assert any(tag.name_lower == "forest" and count == 2 for tag, count in all_tags)
