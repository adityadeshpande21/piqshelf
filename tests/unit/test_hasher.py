import hashlib
from pathlib import Path

from photomanager.indexing.hasher import compute_hash, fast_path_changed
from photomanager.domain.entities import Photo
from photomanager.domain.enums import PhotoStatus


def test_compute_hash(tmp_path: Path) -> None:
    data = b"hello piqshelf"
    f = tmp_path / "test.jpg"
    f.write_bytes(data)
    expected = hashlib.sha256(data).hexdigest()
    assert compute_hash(f) == expected


def test_compute_hash_large_file(tmp_path: Path) -> None:
    # Ensure chunked reading works
    data = b"x" * (200 * 1024)
    f = tmp_path / "big.jpg"
    f.write_bytes(data)
    expected = hashlib.sha256(data).hexdigest()
    assert compute_hash(f) == expected


def _make_photo(path: Path) -> Photo:
    st = path.stat()
    return Photo(
        id=1,
        content_hash="abc",
        path=path,
        filename=path.name,
        mtime=int(st.st_mtime_ns // 1_000_000_000),
        filesize=st.st_size,
        status=PhotoStatus.INDEXED,
    )


def test_fast_path_unchanged(tmp_path: Path) -> None:
    f = tmp_path / "photo.jpg"
    f.write_bytes(b"data")
    photo = _make_photo(f)
    assert not fast_path_changed(f, photo)


def test_fast_path_changed_size(tmp_path: Path) -> None:
    f = tmp_path / "photo.jpg"
    f.write_bytes(b"data")
    photo = _make_photo(f)
    f.write_bytes(b"data_longer")
    assert fast_path_changed(f, photo)
