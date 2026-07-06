from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from photomanager.ai.protocols import TaggerProvider
from photomanager.config.settings import Settings
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.tag_repository import TagRepository
from photomanager.domain.entities import Photo
from photomanager.domain.enums import PhotoStatus, TagSource
from photomanager.indexing.exif import extract_exif
from photomanager.indexing.geocode import reverse_geocode
from photomanager.indexing.hasher import compute_hash, fast_path_changed
from photomanager.indexing.thumbnails import generate_thumbnail


def process_file(
    path: Path,
    repo: PhotoRepository,
    tagger: TaggerProvider,
    settings: Settings,
    write_conn: sqlite3.Connection,
    tag_repo: TagRepository | None = None,
) -> Photo:
    """Process a single file through the indexing pipeline. One transaction per file."""
    st = path.stat()
    mtime = int(st.st_mtime_ns // 1_000_000_000)
    filesize = st.st_size

    # Fast path: unchanged file already in index
    existing_by_path = repo.by_path(path)
    if (
        existing_by_path is not None
        and existing_by_path.status == PhotoStatus.INDEXED
        and not fast_path_changed(path, existing_by_path)
    ):
        # Regenerate the thumbnail if it vanished (e.g. thumbs dir cleared to
        # rebuild at a new THUMB_SIZE) -- generation is otherwise skipped forever
        # because the row already exists.
        if not existing_by_path.thumb_path or not Path(existing_by_path.thumb_path).exists():
            try:
                new_thumb = generate_thumbnail(
                    path, settings.thumbs_dir, existing_by_path.content_hash
                )
                repo.set_thumb_path(existing_by_path.id, new_thumb)
                existing_by_path.thumb_path = new_thumb
            except Exception:
                pass
        return existing_by_path

    content_hash = compute_hash(path)

    # Move detection: hash exists at a different path
    existing_by_hash = repo.by_hash(content_hash)
    if existing_by_hash is not None and existing_by_hash.path != path:
        repo.update_path(existing_by_hash.id, path)
        return repo.by_hash(content_hash) or existing_by_hash

    exif_data = extract_exif(path)
    place = reverse_geocode(exif_data.latitude, exif_data.longitude)

    try:
        thumb_path = generate_thumbnail(path, settings.thumbs_dir, content_hash)
    except Exception:
        thumb_path = None

    tags = tagger.tag(path)

    photo = Photo(
        id=0,
        content_hash=content_hash,
        path=path,
        filename=path.name,
        mtime=mtime,
        filesize=filesize,
        status=PhotoStatus.INDEXED,
        taken_at=exif_data.taken_at,
        latitude=exif_data.latitude,
        longitude=exif_data.longitude,
        place=place,
        camera=exif_data.camera,
        width=exif_data.width,
        height=exif_data.height,
        thumb_path=thumb_path,
        indexed_at=datetime.now(tz=UTC),
    )

    photo_id = repo.upsert(photo)
    photo.id = photo_id

    if tag_repo is not None:
        for name in tags:
            tag = tag_repo.get_or_create(name)
            if not tag_repo.is_suppressed(photo_id, tag.id):
                tag_repo.add(photo_id, tag.id, TagSource.AUTO)

    return photo
