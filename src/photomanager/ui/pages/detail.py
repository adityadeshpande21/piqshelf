from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from nicegui import ui

from photomanager.services import photos as photo_svc
from photomanager.services.context import AppContext
from photomanager.ui import theme


def _image_source(photo) -> str:  # type: ignore[no-untyped-def]
    """Full-resolution original for the lightbox (WKWebView renders HEIC/TIFF
    natively on macOS); falls back to the thumbnail if the original is gone."""
    if photo.path and Path(photo.path).exists():
        return str(photo.path)
    return photo.thumb_path or ""


def render_detail(
    photo_id: int,
    ctx: AppContext,
    photo_ids_in_view: list[int],
    on_close: Callable[[], None] | None,
) -> None:
    """Two-column lightbox: image left, metadata panel right."""
    repo = ctx.write_repo()
    tag_repo = ctx.tag_repo(repo)
    album_repo = ctx.album_repo(repo)

    photo = photo_svc.photo_detail(photo_id, repo)
    if photo is None:
        ui.notify("Photo not found", color="negative")
        return

    current_index = [photo_ids_in_view.index(photo_id) if photo_id in photo_ids_in_view else 0]

    with ui.dialog().props("maximized") as dialog:
        dialog.open()
        if on_close is not None:
            # Who is in a photo may have changed while it was open.
            dialog.on("hide", lambda: on_close())
        with ui.row().classes("w-full h-full gap-0 no-wrap").style("background: var(--pm-bg)"):
            # ── Left: image + nav ──────────────────────────────────────────
            with ui.column().classes("flex-1 items-center justify-center relative"):
                # The whole photo, never cropped, whatever its shape.
                img_el = ui.image(_image_source(photo)).props("fit=contain").classes(
                    "w-full h-screen"
                )

                def go_prev() -> None:
                    if current_index[0] > 0:
                        current_index[0] -= 1
                        _reload(photo_ids_in_view[current_index[0]])

                def go_next() -> None:
                    if current_index[0] < len(photo_ids_in_view) - 1:
                        current_index[0] += 1
                        _reload(photo_ids_in_view[current_index[0]])

                with ui.row().classes("absolute inset-y-0 left-0 right-0 items-center justify-between px-4"):
                    theme.icon_button("chevron_left", on_click=go_prev)
                    theme.icon_button("chevron_right", on_click=go_next)

                fav_pill_container = ui.row().classes(
                    "pm-action-pill absolute items-center gap-1 px-2 py-1"
                ).style("bottom: 20px; left: 50%; transform: translateX(-50%)")

            # ── Right: metadata panel ──────────────────────────────────────
            with ui.column().classes("overflow-y-auto p-4 gap-4 h-screen shrink-0").style(
                "width: 264px; background: var(--pm-surface)"
            ):
                theme.icon_button("close", on_click=dialog.close).classes("self-end")

                meta_col = ui.column().classes("gap-3 w-full")
                _build_meta(meta_col, photo, repo, tag_repo, album_repo, ctx, fav_pill_container)

    def _reload(new_id: int) -> None:
        new_photo = photo_svc.photo_detail(new_id, repo)
        if new_photo is None:
            return
        img_el.source = _image_source(new_photo)
        meta_col.clear()
        fav_pill_container.clear()
        _build_meta(meta_col, new_photo, repo, tag_repo, album_repo, ctx, fav_pill_container)


def _build_meta(col, photo, repo, tag_repo, album_repo, ctx: AppContext, fav_pill_container) -> None:
    from photomanager.ui.components.photo_people import photo_people
    from photomanager.ui.components.tag_editor import TagEditor

    with fav_pill_container:
        _render_favorite_pill(photo, repo)

    with col:
        # Date / place / camera
        _meta_row("calendar_today", photo.taken_at.strftime("%d %b %Y  %H:%M") if photo.taken_at else "Unknown date")
        _meta_row("place", photo.place or "Unknown location")
        _meta_row("camera_alt", photo.camera or "Unknown camera")

        ui.separator()

        photo_people(photo, ctx)

        # Tags
        ui.label("Tags").classes("pm-eyebrow")
        tags = tag_repo.tags_for(photo.id)
        TagEditor(photo.id, tags, tag_repo)

        ui.separator()

        # Albums
        ui.label("Albums").classes("pm-eyebrow")
        albums = album_repo.albums_for_photo(photo.id)
        for album in albums:
            ui.chip(album.name, icon="photo_album").classes(remove="pm-chip", add="pm-tag-alb")

        all_albums = album_repo.list_all()
        if all_albums:
            ui.select(
                {a.id: a.name for a, _ in all_albums},
                label="Add to album",
                on_change=lambda e: album_repo.add_photo(e.value, photo.id),
            ).classes("w-full")


def _render_favorite_pill(photo, repo) -> None:
    def _toggle() -> None:
        photo_svc.toggle_favorite(photo.id, repo)
        photo.favorite = not photo.favorite
        btn.props(f"icon={'favorite' if photo.favorite else 'favorite_border'}")
        btn.classes(toggle="pm-favorite-on")

    btn = ui.button(on_click=_toggle).props(
        f"icon={'favorite' if photo.favorite else 'favorite_border'} round flat"
    )
    if photo.favorite:
        btn.classes(add="pm-favorite-on")


def _meta_row(icon: str, text: str) -> None:
    with ui.row().classes("items-start gap-2"):
        ui.icon(icon, size="xs").style("color: var(--pm-text-muted)")
        ui.label(text).classes("pm-body")
