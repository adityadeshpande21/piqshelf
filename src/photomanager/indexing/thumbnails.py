from __future__ import annotations

from pathlib import Path

from PIL import Image

from photomanager.config.constants import THUMB_SIZE


def generate_thumbnail(source_path: Path, thumbs_dir: Path, content_hash: str) -> str:
    """Generate a thumbnail and return its path relative to thumbs_dir."""
    shard = content_hash[:2]
    out_dir = thumbs_dir / shard
    out_path = out_dir / f"{content_hash}.jpg"

    if out_path.exists():
        return str(out_path)

    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        with Image.open(source_path) as img:
            img = img.convert("RGB")
            img.thumbnail(THUMB_SIZE, Image.LANCZOS)
            img.save(out_path, format="JPEG", quality=80, optimize=True)
    except Exception:
        if out_path.exists():
            out_path.unlink()
        raise

    return str(out_path)
