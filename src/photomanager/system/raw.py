"""Camera RAW files: CR3, NEF, ARW and the others that LibRaw knows.

A camera also saves an ordinary JPEG inside each RAW file: the picture as its screen showed it.
That one is used wherever it is large enough, because it has the colours people remember and
opens many times faster. Only when it is too small, as for a print from a Sony file, is the
picture worked out from the RAW data, and then given the colours of the JPEG.
"""

from __future__ import annotations

import io
import struct
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any, BinaryIO, cast

import numpy as np
import rawpy
from PIL import Image, ImageOps
from PIL.ExifTags import IFD

from photomanager.config.constants import RAW_EXTENSIONS

_CANON = bytes.fromhex("85c0b687820f11e08111f4ce462b6a48")
_CANON_PREVIEW = bytes.fromhex("eaf42b5e1c984b88b9fbb7dc406e4d16")
_ORIENTATION = 274
_TURN = {0: 1, 3: 3, 5: 8, 6: 6}  # LibRaw's way of saying it, in EXIF's
_ENOUGH = 0.9  # a JPEG this close to the full size is the full size


def is_raw(path: Path | str) -> bool:
    return Path(path).suffix.lower() in RAW_EXTENSIONS


@dataclass
class RawDetails:
    """What the file says about the photo. Width and height are as it is seen."""

    main: dict[int, Any] = field(default_factory=dict)
    detail: dict[int, Any] = field(default_factory=dict)
    gps: dict[int, Any] = field(default_factory=dict)
    width: int | None = None
    height: int | None = None
    orientation: int = 1


# ---- pictures ----


def open_raw(path: Path, at_least: int | None = None) -> Image.Image:
    """The photo, the right way up. `at_least`: pixels needed on the short side (None: all there are)."""
    try:
        with rawpy.imread(str(path)) as raw:
            preview = _camera_jpeg(raw)
            full = _sensor_size(raw)
            if preview is not None and (
                min(preview.size) >= (at_least or max(preview.size) + 1)
                or max(preview.size) >= _ENOUGH * max(full)
            ):
                return preview
            pixels = raw.postprocess(
                use_camera_wb=True, half_size=bool(at_least and min(full) // 2 >= at_least)
            )
            picture = Image.fromarray(pixels)  # LibRaw has turned it already
            return _like(picture, preview) if preview is not None else picture
    except rawpy.LibRawError:
        found = largest_jpeg(path)  # newer phones pack the RAW data in a way LibRaw can't open yet
        if found is None:
            raise
        return found


def _camera_jpeg(raw: rawpy.RawPy) -> Image.Image | None:
    try:
        thumb = raw.extract_thumb()
    except rawpy.LibRawError:
        return None
    turn = _TURN.get(raw.sizes.flip, 1)
    if thumb.format == rawpy.ThumbFormat.BITMAP:
        return _turned(Image.fromarray(np.asarray(thumb.data)), turn)
    try:
        picture = Image.open(io.BytesIO(thumb.data))
        own = picture.getexif().get(_ORIENTATION)
        return _turned(picture, int(own) if own else turn)
    except OSError:
        return None


def _turned(picture: Image.Image, orientation: int) -> Image.Image:
    icc = picture.info.get("icc_profile")
    picture.load()
    if orientation != 1:
        picture.getexif()[_ORIENTATION] = orientation
        picture = ImageOps.exif_transpose(picture)
    clean = picture.copy()
    clean.info = {"icc_profile": icc} if icc else {}
    clean.getexif().clear()
    return clean


def _sensor_size(raw: rawpy.RawPy) -> tuple[int, int]:
    s = raw.sizes
    width, height = (s.crop_width, s.crop_height) if s.crop_width and s.crop_height else (s.width, s.height)
    if 0 in (width, height) or max(width, height) > max(s.width, s.height):
        width, height = s.width, s.height
    return (height, width) if s.flip in (5, 6) else (width, height)


def _like(picture: Image.Image, model: Image.Image) -> Image.Image:
    """Gives `picture` the shape and the colours of `model`, the same photo made by the camera.
    So a print looks like the photo on the screen."""
    shape, wanted = picture.width / picture.height, model.width / model.height
    if abs(shape / wanted - 1) > 0.005:  # the camera was set to another shape, or trims its edges
        picture = ImageOps.fit(
            picture,
            (round(picture.height * wanted), picture.height) if shape > wanted
            else (picture.width, round(picture.width / wanted)),
            Image.Resampling.LANCZOS,
        )
    small = np.asarray(picture.resize((400, 400), Image.Resampling.BOX).convert("RGB"))
    goal = np.asarray(model.resize((400, 400), Image.Resampling.BOX).convert("RGB"))
    steps, table = np.arange(256), []
    for c in range(3):
        have = np.cumsum(np.bincount(small[..., c].ravel(), minlength=256)) / small[..., c].size
        want = np.cumsum(np.bincount(goal[..., c].ravel(), minlength=256)) / goal[..., c].size
        curve = np.interp(have, want, steps)
        curve = np.convolve(np.pad(curve, 6, mode="edge"), np.ones(13) / 13, "valid")  # no banding
        table += np.maximum.accumulate(curve).round().clip(0, 255).astype(int).tolist()
    result = picture.convert("RGB").point(table)
    if model.info.get("icc_profile"):
        result.info["icc_profile"] = model.info["icc_profile"]
    return result


def largest_jpeg(path: Path) -> Image.Image | None:
    """The largest JPEG inside a file that LibRaw can't open."""
    best: Image.Image | None = None
    turn = 1
    with path.open("rb") as f:
        try:
            turn = int(details_in(f).main.get(_ORIENTATION) or 1)
            places = list(_canon_jpegs(f)) if _is_canon(f) else list(_tiff_jpegs(f))
        except (OSError, struct.error, ValueError, SyntaxError):
            places = []
        for start, size in places:
            f.seek(start)
            try:
                picture = Image.open(io.BytesIO(f.read(size)))
                if best is None or max(picture.size) > max(best.size):
                    picture.load()
                    best = picture
            except (OSError, SyntaxError):
                continue
    return _turned(best, int(best.getexif().get(_ORIENTATION) or turn)) if best is not None else None


# ---- what the file says ----


def raw_details(path: Path) -> RawDetails:
    with path.open("rb") as f:
        found = details_in(f)
    jpeg: Image.Image | None
    full = (0, 0)
    try:
        with rawpy.imread(str(path)) as raw:
            jpeg, full = None, _sensor_size(raw)
            found.orientation = _TURN.get(raw.sizes.flip, 1)
            try:
                thumb = raw.extract_thumb()
                if thumb.format == rawpy.ThumbFormat.JPEG:
                    jpeg = Image.open(io.BytesIO(thumb.data))
                    inside = jpeg.getexif()
                    found.orientation = int(inside.get(_ORIENTATION) or found.orientation)
                    # Fujifilm and Panasonic keep the details only there.
                    found.main = {**dict(inside), **found.main}
                    found.detail = found.detail or dict(inside.get_ifd(IFD.Exif))
                    found.gps = found.gps or dict(inside.get_ifd(IFD.GPSInfo))
            except (rawpy.LibRawError, OSError):
                pass
    except rawpy.LibRawError:
        jpeg = largest_jpeg(path)
        if jpeg is None:
            raise
        found.orientation = int(found.main.get(_ORIENTATION) or 1)
        found.width, found.height = jpeg.size
        return found
    if jpeg is not None:
        # The shape is the JPEG's, which is what is shown. The size is what the sensor gives.
        width, height = jpeg.size
        if found.orientation >= 5:
            width, height = height, width
        more = max(full) / max(width, height)
        if more > 1 / _ENOUGH:
            width, height = round(width * more), round(height * more)
        full = (width, height)
    found.width, found.height = full
    return found


def details_in(f: BinaryIO) -> RawDetails:
    """Date, camera and place, from the file's own tables."""
    found = RawDetails()
    try:
        if _is_canon(f):
            parts = {name: _at(f, start, size) for name, start, size in _canon_boxes(f) if name.startswith(b"CMT")}
            found.main = _table(parts.get(b"CMT1"))
            found.detail = _table(parts.get(b"CMT2"))
            found.gps = _table(parts.get(b"CMT4"))
        elif (head := _at(f, 0, 4))[:2] in (b"II", b"MM"):
            exif = Image.Exif()
            exif.load_from_fp(cast(IO[bytes], _Ordinary(f, head)))
            found.main = dict(exif)
            found.detail = dict(exif.get_ifd(IFD.Exif))
            found.gps = dict(exif.get_ifd(IFD.GPSInfo))
    except (OSError, struct.error, ValueError, SyntaxError, KeyError, TypeError):
        pass
    return found


def _at(f: BinaryIO, start: int, size: int) -> bytes:
    f.seek(start)
    return f.read(size)


def _table(data: bytes | None) -> dict[int, Any]:
    if not data:
        return {}
    exif = Image.Exif()
    exif.load_from_fp(io.BytesIO(data))
    return dict(exif)


class _Ordinary(io.RawIOBase):
    """Olympus and Panasonic write their own mark at the start of a TIFF table. This reads the
    file as if the usual one were there."""

    def __init__(self, f: BinaryIO, head: bytes) -> None:
        self._f, self._at = f, 0
        self._head = b"II*\0" if head[:2] == b"II" else b"MM\0*"

    def seek(self, offset: int, whence: int = 0) -> int:
        self._at = self._f.seek(offset, whence)
        return self._at

    def tell(self) -> int:
        return self._at

    def read(self, size: int = -1) -> bytes:
        self._f.seek(self._at)
        data = self._f.read(size)
        if self._at < 4:
            data = (self._head[self._at :] + data[4 - self._at :])[: len(data)]
        self._at += len(data)
        return data


def _tiff_jpegs(f: BinaryIO) -> Iterator[tuple[int, int]]:
    """(start, size) of every JPEG that the tables of a TIFF file point to."""
    order = "<" if _at(f, 0, 2) == b"II" else ">"
    seen: set[int] = set()
    todo = [struct.unpack(order + "I", _at(f, 4, 4))[0]]
    while todo:
        at = todo.pop()
        if not at or at in seen or len(seen) > 40:
            continue
        seen.add(at)
        count = struct.unpack(order + "H", _at(f, at, 2))[0]
        rows = _at(f, at + 2, 12 * count + 4)
        tags: dict[int, tuple[int, ...]] = {}
        for n in range(count):
            tag, kind, many = struct.unpack_from(order + "HHI", rows, 12 * n)
            if kind not in (3, 4, 13) or many > 64:
                continue
            code, size = ("H", 2) if kind == 3 else ("I", 4)
            data = rows[12 * n + 8 : 12 * n + 12]
            if many * size > 4:
                data = _at(f, struct.unpack(order + "I", data)[0], many * size)
            tags[tag] = struct.unpack_from(f"{order}{many}{code}", data)
        todo += [*tags.get(330, ()), struct.unpack_from(order + "I", rows, 12 * count)[0]]
        if 513 in tags and 514 in tags:
            yield tags[513][0], tags[514][0]
        elif tags.get(259, (0,))[0] in (6, 7) and len(tags.get(273, ())) == 1 and 279 in tags:
            yield tags[273][0], tags[279][0]


def _is_canon(f: BinaryIO) -> bool:
    return _at(f, 4, 8) == b"ftypcrx "


def _canon_boxes(f: BinaryIO, start: int = 0, end: int | None = None) -> Iterator[tuple[bytes, int, int]]:
    """(name, start, size) of the boxes in a CR3 file that matter here."""
    end = end if end is not None else f.seek(0, 2)
    while start + 8 <= end:
        size, name = struct.unpack(">I4s", _at(f, start, 8))
        head = 8
        if size == 1:
            size, head = struct.unpack(">Q", _at(f, start + 8, 8))[0], 16
        size = size or end - start
        if size < head:
            return
        inside, last = start + head, min(start + size, end)
        kind = _at(f, inside, 16) if name == b"uuid" else b""
        if name in (b"moov", b"trak", b"mdia", b"minf", b"stbl"):
            yield name, inside, last - inside
            yield from _canon_boxes(f, inside, last)
        elif kind == _CANON:
            yield from _canon_boxes(f, inside + 16, last)
        elif kind == _CANON_PREVIEW:
            yield from _canon_boxes(f, inside + 24, last)
        else:
            yield name, inside, last - inside
        start += size


def _canon_jpegs(f: BinaryIO) -> Iterator[tuple[int, int]]:
    first_size: int | None = None
    done = False
    for name, start, _ in _canon_boxes(f):
        if name == b"PRVW":
            yield start + 16, struct.unpack(">I", _at(f, start + 12, 4))[0]
        elif name == b"stsz" and first_size is None:  # the first track is the full-size JPEG
            one, _, listed = struct.unpack(">III", _at(f, start + 4, 12))
            first_size = one or listed
        elif name == b"co64" and first_size and not done:
            done = True
            yield struct.unpack(">Q", _at(f, start + 8, 8))[0], first_size
