from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from PIL import Image
from PIL.ExifTags import IFD, TAGS

from photomanager.domain.entities import ExifData
from photomanager.domain.names import date_from_name
from photomanager.system.images import orientation_of
from photomanager.system.raw import is_raw, raw_details

_EXIF_DATETIME_FMT = "%Y:%m:%d %H:%M:%S"


def _parse_gps(gps_info: dict[int, Any]) -> tuple[float | None, float | None]:
    try:
        def dms_to_decimal(dms: tuple[Any, ...], ref: str) -> float:
            d, m, s = float(dms[0]), float(dms[1]), float(dms[2])
            val = d + m / 60 + s / 3600
            if ref in ("S", "W"):
                val = -val
            return val

        lat = dms_to_decimal(gps_info[2], gps_info[1])
        lon = dms_to_decimal(gps_info[4], gps_info[3])
        return lat, lon
    except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError):
        return None, None


def _text(value: object) -> str:
    return str(value or "").replace("\x00", "").strip()


def _named(tags: Mapping[int, Any]) -> dict[str | int, Any]:
    return {TAGS.get(k, k): v for k, v in tags.items()}


def extract_exif(path: Path) -> ExifData:
    """Date, place and camera for any format the app can open, HEIC and camera RAW included, with
    width and height as the photo is seen (after turning it the right way up)."""
    try:
        if is_raw(path):
            file = raw_details(path)
            main, detail, gps = _named(file.main), _named(file.detail), file.gps
            width, height, orientation = file.width, file.height, 1  # as it is seen
        else:
            with Image.open(path) as img:
                width, height = img.size
                orientation = orientation_of(img)
                raw = img.getexif()
                main, detail = _named(raw), _named(raw.get_ifd(IFD.Exif))
                gps = raw.get_ifd(IFD.GPSInfo)
    except Exception:
        return ExifData()

    if orientation >= 5:
        width, height = height, width

    taken_at: datetime | None = None
    for key in ("DateTimeOriginal", "DateTime", "DateTimeDigitized"):
        value = _text(detail.get(key) or main.get(key))
        try:
            taken_at = datetime.strptime(value, _EXIF_DATETIME_FMT).replace(tzinfo=UTC)
            break
        except ValueError:
            continue

    if taken_at is None:
        taken_at = date_from_name(path.name)

    lat, lon = _parse_gps(gps) if gps else (None, None)

    make, model = _text(main.get("Make")), _text(main.get("Model"))
    camera = f"{make} {model}".strip() or None

    return ExifData(
        taken_at=taken_at,
        latitude=lat,
        longitude=lon,
        camera=camera,
        width=width,
        height=height,
        orientation=orientation,
    )
