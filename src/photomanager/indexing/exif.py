from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from PIL import Image
from PIL.ExifTags import TAGS

from photomanager.domain.entities import ExifData

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

_EXIF_DATETIME_FMT = "%Y:%m:%d %H:%M:%S"


def _parse_gps(gps_info: dict) -> tuple[float | None, float | None]:
    try:
        def dms_to_decimal(dms: tuple, ref: str) -> float:
            d, m, s = float(dms[0]), float(dms[1]), float(dms[2])
            val = d + m / 60 + s / 3600
            if ref in ("S", "W"):
                val = -val
            return val

        lat = dms_to_decimal(gps_info[2], gps_info[1])
        lon = dms_to_decimal(gps_info[4], gps_info[3])
        return lat, lon
    except (KeyError, TypeError, ZeroDivisionError):
        return None, None


def extract_exif(path: Path) -> ExifData:
    try:
        with Image.open(path) as img:
            width, height = img.size
            raw_exif = img._getexif() if hasattr(img, "_getexif") else None
    except Exception:
        return ExifData()

    if not raw_exif:
        return ExifData(width=width, height=height)

    exif: dict = {TAGS.get(k, k): v for k, v in raw_exif.items()}

    taken_at: datetime | None = None
    for key in ("DateTimeOriginal", "DateTime", "DateTimeDigitized"):
        if key in exif:
            try:
                taken_at = datetime.strptime(exif[key], _EXIF_DATETIME_FMT).replace(
                    tzinfo=UTC
                )
                break
            except ValueError:
                continue

    lat, lon = None, None
    if "GPSInfo" in exif:
        lat, lon = _parse_gps(exif["GPSInfo"])

    camera: str | None = None
    make = exif.get("Make", "").strip()
    model = exif.get("Model", "").strip()
    if make or model:
        camera = f"{make} {model}".strip() if make and model else (make or model)

    return ExifData(
        taken_at=taken_at,
        latitude=lat,
        longitude=lon,
        camera=camera,
        width=width,
        height=height,
    )
