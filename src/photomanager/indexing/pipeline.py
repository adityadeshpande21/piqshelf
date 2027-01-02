from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from photomanager.ai.protocols import TaggerProvider
from photomanager.config.constants import META_VERSION
from photomanager.config.settings import Settings
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.tag_repository import TagRepository
from photomanager.domain.entities import Photo, Source
from photomanager.domain.enums import PhotoStatus, TagSource
from photomanager.indexing.exif import extract_exif
from photomanager.indexing.geocode import reverse_geocode
from photomanager.indexing.hasher import compute_hash, fast_path_changed
from photomanager.indexing.thumbnails import generate_thumbnail


def _read_photo(
    path: Path, content_hash: str, settings: Settings, source: Source | None, refresh: bool = False
) -> Photo:
    """Everything the file itself says. `refresh` also redoes a thumbnail that an older
    version may have saved sideways."""
    st = path.stat()
    exif = extract_exif(path)
    thumb_path: str | None
    try:
        thumb_path = generate_thumbnail(
            path, settings.thumbs_for(source), content_hash, force=refresh and exif.orientation != 1
        )
    except Exception:
        thumb_path = None
    return Photo(
        id=0,
        content_hash=content_hash,
        path=path,
        filename=path.name,
        mtime=int(st.st_mtime_ns // 1_000_000_000),
        filesize=st.st_size,
        status=PhotoStatus.INDEXED,
        taken_at=exif.taken_at,
        latitude=exif.latitude,
        longitude=exif.longitude,
        place=reverse_geocode(exif.latitude, exif.longitude),
        camera=exif.camera,
        width=exif.width,
        height=exif.height,
        thumb_path=thumb_path,
        indexed_at=datetime.now(tz=UTC),
        meta_version=META_VERSION,
        source_id=source.id if source else None,
    )


def _stored(repo: PhotoRepository, photo_id: int) -> Photo:
    photo = repo.get(photo_id)
    assert photo is not None
    return photo


def _release_path(repo: PhotoRepository, photo: Photo) -> None:
    """Another photo now lives at this photo's path. Carry on with an exact copy if there
    is one, otherwise the photo is missing (and keeps its tags in case it comes back)."""
    for copy, source_id in repo.copies_of(photo.id):
        if copy.is_file() or repo.is_away(source_id):
            repo.update_path(photo.id, copy, source_id=source_id)
            return
    repo.set_status(photo.id, PhotoStatus.MISSING)


def process_file(
    path: Path,
    repo: PhotoRepository,
    tagger: TaggerProvider,
    settings: Settings,
    write_conn: sqlite3.Connection,
    tag_repo: TagRepository | None = None,
    source: Source | None = None,
) -> Photo:
    """Process a single file through the indexing pipeline."""
    source_id = source.id if source else None
    here = repo.by_path(path)

    # Fast path: unchanged file already in the index
    if here is not None and here.status == PhotoStatus.INDEXED and not fast_path_changed(path, here):
        if here.meta_version < META_VERSION:
            repo.rewrite(here.id, _read_photo(path, here.content_hash, settings, source, refresh=True))
            return _stored(repo, here.id)
        # Regenerate the thumbnail if it vanished (e.g. thumbs dir cleared to
        # rebuild at a new THUMB_SIZE) -- generation is otherwise skipped forever
        # because the row already exists.
        if not here.thumb_path or not Path(here.thumb_path).exists():
            try:
                here.thumb_path = generate_thumbnail(
                    path, settings.thumbs_for(source), here.content_hash
                )
                repo.set_thumb_path(here.id, here.thumb_path)
            except Exception:
                pass
        return here

    st = path.stat()
    mtime, filesize = int(st.st_mtime_ns // 1_000_000_000), st.st_size

    copy = repo.copy_at(path)
    if copy is not None and copy[1:] == (mtime, filesize):
        return _stored(repo, copy[0])

    content_hash = compute_hash(path)
    same = repo.by_hash(content_hash)

    if same is not None and same.path != path:
        if here is not None and here.status == PhotoStatus.INDEXED:
            _release_path(repo, here)
        if same.status == PhotoStatus.INDEXED and (same.path.is_file() or repo.is_away(same.source_id)):
            # Both files are there, perhaps on a drive that is away right now: an exact copy.
            repo.add_copy(same.id, path, mtime, filesize, source_id)
            return same
        repo.update_path(same.id, path, mtime, filesize, source_id)  # the photo has moved
        return _stored(repo, same.id)

    if copy is not None:
        repo.remove_copy(str(path))  # used to be a copy, but its contents changed

    photo = _read_photo(path, content_hash, settings, source)

    if same is not None:
        repo.rewrite(same.id, photo)  # touched, back after going missing, or never finished
        photo_id = same.id
    elif here is not None and _is_edit(here, photo) and not repo.copies_of(here.id):
        repo.rewrite(here.id, photo)
        photo_id = here.id
    else:
        if here is not None and here.status == PhotoStatus.INDEXED:
            _release_path(repo, here)
        photo_id = repo.upsert(photo)

    if tag_repo is not None:
        for name in tagger.tag(path):
            tag = tag_repo.get_or_create(name)
            if not tag_repo.is_suppressed(photo_id, tag.id):
                tag_repo.add(photo_id, tag.id, TagSource.AUTO)

    return _stored(repo, photo_id)


def _is_edit(before: Photo, now: Photo) -> bool:
    """New contents at a known path: the same photo edited, or a different photo that took
    over the file name? Editors keep the moment the photo was taken."""
    if before.taken_at is None and before.meta_version < META_VERSION:
        return True  # an older version couldn't read this photo's date, so it can't be compared
    return before.taken_at == now.taken_at
