from __future__ import annotations

from pathlib import Path

from PIL import Image

from photomanager.config.constants import THUMB_SIZE
from photomanager.system.images import open_upright


def generate_thumbnail(
    source_path: Path, thumbs_dir: Path, content_hash: str, force: bool = False
) -> str:
    """Generate an upright thumbnail and return its path."""
    shard = content_hash[:2]
    out_dir = thumbs_dir / shard
    out_path = out_dir / f"{content_hash}.jpg"
    part_path = out_dir / f"{content_hash}.part"

    if out_path.exists() and not force:
        return str(out_path)

    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        img = open_upright(source_path, at_least=max(THUMB_SIZE) * 2)
        img.thumbnail(THUMB_SIZE, Image.Resampling.LANCZOS)
        img.save(part_path, format="JPEG", quality=80, optimize=True)
        part_path.replace(out_path)  # never leaves a half-written thumbnail behind
    except Exception:
        part_path.unlink(missing_ok=True)
        raise

    return str(out_path)
