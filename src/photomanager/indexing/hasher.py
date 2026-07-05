from __future__ import annotations

import hashlib
from pathlib import Path

from photomanager.domain.entities import Photo

_CHUNK_SIZE = 64 * 1024  # 64 KB


def compute_hash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(_CHUNK_SIZE):
            h.update(chunk)
    return h.hexdigest()


def fast_path_changed(path: Path, existing: Photo) -> bool:
    """True if mtime or size differs — skip full hashing if unchanged."""
    try:
        st = path.stat()
        return int(st.st_mtime_ns // 1_000_000_000) != existing.mtime or st.st_size != existing.filesize
    except OSError:
        return True
