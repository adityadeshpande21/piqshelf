"""Hands photos and lists of photos to the window. The address holds a secret made at every
start, so no other program or website can ask for anything."""

from __future__ import annotations

import io
import secrets
from pathlib import Path

from fastapi import Response
from fastapi.responses import FileResponse, JSONResponse
from nicegui import app

from photomanager.services.context import AppContext
from photomanager.system.images import open_upright

BASE = f"/pq-{secrets.token_urlsafe(18)}"
FONTS = "/pq-fonts"
_WEB = Path(__file__).parent / "web"
_FOREVER = {"Cache-Control": "private, max-age=31536000, immutable"}
_AS_IT_IS = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
_LARGEST = 3000
_SHARP = 1080  # pixels on the short side; most RAW files have a JPEG of this size ready


def thumb(photo_id: int | None, version: str = "0") -> str:
    return f"{BASE}/thumb/{photo_id}?v={version}" if photo_id else ""


def install(ctx: AppContext) -> None:
    views = ctx.views

    def file_of(photo_id: int, column: str) -> Path | None:
        row = views.conn().execute("SELECT path, thumb_path FROM photo WHERE id = ?", (photo_id,)).fetchone()
        path = Path(row[column]) if row and row[column] else None
        try:
            return path if path is not None and path.is_file() else None
        except OSError:
            return None

    @app.get(f"{BASE}/thumb/{{photo_id}}")
    def thumbnail(photo_id: int) -> Response:
        path = file_of(photo_id, "thumb_path")
        return FileResponse(path, media_type="image/jpeg", headers=_FOREVER) if path else Response(status_code=404)

    @app.get(f"{BASE}/photo/{{photo_id}}")
    def photo(photo_id: int) -> Response:
        path = file_of(photo_id, "path")
        if path is None:
            return Response(status_code=404)
        kind = _AS_IT_IS.get(path.suffix.lower())
        if kind:
            return FileResponse(path, media_type=kind, headers=_FOREVER)
        try:  # HEIC, TIFF and camera RAW, which a window can't show by itself
            image = open_upright(path, at_least=_SHARP)
        except Exception:
            return Response(status_code=404)
        image.thumbnail((_LARGEST, _LARGEST))
        out = io.BytesIO()
        image.save(out, "JPEG", quality=90)
        return Response(out.getvalue(), media_type="image/jpeg", headers=_FOREVER)

    @app.get(f"{BASE}/wall/{{key}}/{{section}}")
    def wall(key: str, section: str, offset: int = 0, limit: int = 90) -> Response:
        view = views.get(key)
        if view is None:
            return Response(status_code=404)
        return JSONResponse(views.rows(view, section, max(0, offset), min(500, limit)))

    @app.get(f"{BASE}/ids/{{key}}")
    def ids(key: str, first: int = 0, last: int = 0) -> Response:
        view = views.get(key)
        return JSONResponse(views.ids(view, max(0, first), last)) if view else Response(status_code=404)

    @app.get(f"{BASE}/at/{{key}}/{{index}}")
    def at(key: str, index: int) -> Response:
        view = views.get(key)
        photo_id = views.at(view, index) if view else None
        if photo_id is None:
            return Response(status_code=404)
        row = views.conn().execute(
            "SELECT width, height, content_hash, thumb_path FROM photo WHERE id = ?", (photo_id,)
        ).fetchone()
        ratio = row["width"] / row["height"] if row["width"] and row["height"] else 1.5
        return JSONResponse(
            {
                "id": photo_id, "ratio": ratio, "w": row["width"],
                "ver": row["content_hash"][:8] if row["thumb_path"] else "0",
                "away": file_of(photo_id, "path") is None,
            }
        )

    app.add_static_files(FONTS, _WEB / "fonts", max_cache_age=31536000)
