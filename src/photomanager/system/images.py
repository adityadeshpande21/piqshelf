from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageCms, ImageOps

from photomanager.system.raw import is_raw, open_raw

try:
    from pillow_heif import register_heif_opener

    register_heif_opener()
except ImportError:
    pass

_SRGB = ImageCms.createProfile("sRGB")


def orientation_of(img: Image.Image) -> int:
    """The rotation a viewer still has to apply. HEIC files store rotation in the
    container and pillow-heif applies it while reading, so they never need more."""
    if img.format in ("HEIF", "AVIF"):
        return 1
    return int(img.getexif().get(274, 1) or 1)


def open_upright(path: Path, at_least: int | None = None) -> Image.Image:
    """The photo as a person sees it: turned the right way up and in ordinary sRGB.

    Phones held upright store the picture sideways plus a note saying how to turn it.
    Everything that looks at pixels (thumbnails, prints, face finding, shared copies)
    must go through here. `at_least` lets JPEG skip most of the decoding work when only
    that many pixels on the short side are needed, and lets a camera RAW file answer with the
    JPEG inside it.
    """
    with open_raw(path, at_least) if is_raw(path) else Image.open(path) as raw:
        if at_least:
            raw.draft("RGB", (at_least, at_least))
        icc = raw.info.get("icc_profile")
        img = raw if orientation_of(raw) == 1 else ImageOps.exif_transpose(raw)
        if img.mode.startswith("I;16"):
            return img.point(lambda p: p / 256).convert("L").convert("RGB")
        if img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info:
            rgba = img.convert("RGBA")
            flat = Image.new("RGB", rgba.size, "white")
            flat.paste(rgba, mask=rgba.getchannel("A"))
            img = flat
        if icc and img.mode in ("RGB", "CMYK", "L"):
            try:
                converted = ImageCms.profileToProfile(
                    img, ImageCms.ImageCmsProfile(io.BytesIO(icc)), _SRGB, outputMode="RGB"
                )
                if converted is not None:
                    return converted
            except (ImageCms.PyCMSError, OSError):
                pass
        return img.convert("RGB")
