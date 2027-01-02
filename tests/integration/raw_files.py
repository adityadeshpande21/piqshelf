"""Makes small camera RAW files: a CR3 as Canon lays it out, and a DNG that LibRaw can develop."""

import io
import struct
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image

TAKEN = datetime(2024, 3, 25, 11, 30, 5)
CANON = bytes.fromhex("85c0b687820f11e08111f4ce462b6a48")
CANON_PREVIEW = bytes.fromhex("eaf42b5e1c984b88b9fbb7dc406e4d16")


def picture(width: int = 300, height: int = 200) -> Image.Image:
    """Red on the left, blue on the right, lighter towards the top."""
    x = np.linspace(0, 1, width)[None, :].repeat(height, 0)
    y = np.linspace(1, 0.3, height)[:, None].repeat(width, 1)
    return Image.fromarray((np.stack([(1 - x) * y, 0.3 * y, x * y], -1) * 230).astype(np.uint8))


def jpeg(image: Image.Image, **save: object) -> bytes:
    out = io.BytesIO()
    image.save(out, "JPEG", quality=92, **save)
    return out.getvalue()


def write_jpeg(path: Path, taken: datetime = TAKEN, camera: str = "EOS R6", image: Image.Image | None = None) -> Path:
    exif = Image.Exif()
    exif[271], exif[272] = "Canon", camera
    exif.get_ifd(0x8769)[36867] = f"{taken:%Y:%m:%d %H:%M:%S}"
    path.write_bytes(jpeg(image or picture(), exif=exif))
    return path


def _box(name: bytes, data: bytes) -> bytes:
    return struct.pack(">I4s", len(data) + 8, name) + data


def _tiff(tags: dict[int, object]) -> bytes:
    exif = Image.Exif()
    exif.update(tags)
    return exif.tobytes()[6:]


def write_cr3(
    path: Path, taken: datetime = TAKEN, camera: str = "EOS R6", turned: int = 1, image: Image.Image | None = None
) -> Path:
    image = image or picture()
    full, small = jpeg(image), jpeg(image.resize((image.width // 3, image.height // 3)))
    about = _box(b"CMT1", _tiff({271: "Canon", 272: camera, 274: turned}))
    about += _box(b"CMT2", _tiff({36867: f"{taken:%Y:%m:%d %H:%M:%S}"}))
    about += _box(b"CMT4", _tiff({1: "N", 2: (18.0, 31.0, 12.0), 3: "E", 4: (73.0, 51.0, 0.0)}))
    preview = struct.pack(">IHHHHI", 0, 1, *(n // 3 for n in image.size), 1, len(small)) + small

    def whole(at: int) -> bytes:
        table = _box(b"stsz", struct.pack(">IIII", 0, 0, 1, len(full))) + _box(b"co64", struct.pack(">IIQ", 0, 1, at))
        track = _box(b"trak", _box(b"mdia", _box(b"minf", _box(b"stbl", table))))
        return (
            _box(b"ftyp", b"crx \0\0\0\1crx isom")
            + _box(b"moov", _box(b"uuid", CANON + about) + track)
            + _box(b"uuid", CANON_PREVIEW + bytes(8) + _box(b"PRVW", preview))
        )

    start = len(whole(0)) + 8
    path.write_bytes(whole(start) + _box(b"mdat", full))
    return path


def write_dng(path: Path, preview_width: int = 90, width: int = 300, height: int = 200) -> Path:
    """Its JPEG is smaller than the photo, as in files from Sony and older Canon cameras."""
    image = picture(width, height)
    small = jpeg(image.resize((preview_width, preview_width * height // width)))
    rgb = (np.asarray(image).astype(float) / 255) ** 2.2
    cfa = np.empty((height, width))
    cfa[0::2, 0::2], cfa[0::2, 1::2] = rgb[0::2, 0::2, 0], rgb[0::2, 1::2, 1]
    cfa[1::2, 0::2], cfa[1::2, 1::2] = rgb[1::2, 0::2, 1], rgb[1::2, 1::2, 2]
    sensor = (cfa * 16000).astype("<u2").tobytes()

    def table(rows: list[tuple[int, int, tuple[int, ...] | bytes]], at: int) -> bytes:
        rows, extra = sorted(rows), b""
        out = struct.pack("<H", len(rows))
        after = at + 2 + 12 * len(rows) + 4
        for tag, kind, values in rows:
            code = {1: "B", 2: "s", 3: "H", 4: "I", 5: "II", 10: "ii"}[kind]
            if isinstance(values, bytes):
                data, count = values, len(values)
            else:
                count = len(values) // len(code)
                data = struct.pack(f"<{code * count}", *values)
            if len(data) > 4:
                out += struct.pack("<HHII", tag, kind, count, after + len(extra))
                extra += data + bytes(len(data) % 2)
            else:
                out += struct.pack("<HHI", tag, kind, count) + data.ljust(4, b"\0")
        return out + struct.pack("<I", 0) + extra

    def whole(sub: int, small_at: int, sensor_at: int) -> tuple[bytes, bytes]:
        main = table([
            (254, 4, (1,)), (256, 4, (preview_width,)), (257, 4, (preview_width * height // width,)),
            (258, 3, (8, 8, 8)), (259, 3, (7,)), (262, 3, (6,)), (271, 2, b"Canon\0"), (272, 2, b"EOS R6\0"),
            (273, 4, (small_at,)), (274, 3, (1,)), (277, 3, (3,)), (278, 4, (height,)), (279, 4, (len(small),)),
            (306, 2, f"{TAKEN:%Y:%m:%d %H:%M:%S}\0".encode()), (330, 4, (sub,)), (50706, 1, (1, 4, 0, 0)),
            (50708, 2, b"Canon EOS R6\0"), (50721, 10, (1, 1, 0, 1, 0, 1, 0, 1, 1, 1, 0, 1, 0, 1, 0, 1, 1, 1)),
            (50728, 5, (1, 1, 1, 1, 1, 1)), (50778, 3, (21,)),
        ], 8)
        raw = table([
            (254, 4, (0,)), (256, 4, (width,)), (257, 4, (height,)), (258, 3, (16,)), (259, 3, (1,)),
            (262, 3, (32803,)), (273, 4, (sensor_at,)), (277, 3, (1,)), (278, 4, (height,)), (279, 4, (len(sensor),)),
            (33421, 3, (2, 2)), (33422, 1, (0, 1, 1, 2)), (50714, 3, (0,)), (50717, 3, (16000,)),
        ], sub)
        return main, raw

    main, raw = whole(0, 0, 0)
    sub = 8 + len(main)
    small_at = sub + len(raw)
    main, raw = whole(sub, small_at, small_at + len(small) + len(small) % 2)
    path.write_bytes(b"II*\0" + struct.pack("<I", 8) + main + raw + small + bytes(len(small) % 2) + sensor)
    return path
