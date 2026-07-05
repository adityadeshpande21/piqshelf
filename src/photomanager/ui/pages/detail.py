from __future__ import annotations

from nicegui import ui

from photomanager.services import photos as photo_svc
from photomanager.services.context import AppContext


def render_detail(
    photo_id: int,
    ctx: AppContext,
    photo_ids_in_view: list[int],
    on_close: object,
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
        with ui.row().classes("w-full h-full bg-gray-900 gap-0"):
            # ── Left: image + nav ──────────────────────────────────────────
            with ui.column().classes("flex-1 items-center justify-center relative"):
                img_el = ui.image(photo.thumb_path or "").classes(
                    "max-h-screen max-w-full object-contain"
                )

                # Prev / Next
                def go_prev() -> None:
                    if current_index[0] > 0:
                        current_index[0] -= 1
                        _reload(photo_ids_in_view[current_index[0]])

                def go_next() -> None:
                    if current_index[0] < len(photo_ids_in_view) - 1:
                        current_index[0] += 1
                        _reload(photo_ids_in_view[current_index[0]])

                with ui.row().classes("absolute bottom-4 left-0 right-0 justify-center gap-4"):
                    ui.button(icon="chevron_left", on_click=go_prev).props("round flat color=white")
                    ui.button(icon="chevron_right", on_click=go_next).props("round flat color=white")

            # ── Right: metadata panel ──────────────────────────────────────
            with ui.column().classes("w-72 bg-white h-full overflow-y-auto p-4 gap-4"):
                ui.button(icon="close", on_click=dialog.close).props("flat dense").classes("self-end")

                meta_col = ui.column().classes("gap-3 w-full")
                _build_meta(meta_col, photo, repo, tag_repo, album_repo, ctx)

    def _reload(new_id: int) -> None:
        new_photo = photo_svc.photo_detail(new_id, repo)
        if new_photo is None:
            return
        img_el.source = new_photo.thumb_path or ""
        meta_col.clear()
        _build_meta(meta_col, new_photo, repo, tag_repo, album_repo, ctx)


def _build_meta(col: ui.column, photo, repo, tag_repo, album_repo, ctx: AppContext) -> None:
    from photomanager.ui.components.tag_editor import TagEditor

    with col:
        # Date / place / camera
        _meta_row("calendar_today", photo.taken_at.strftime("%d %b %Y  %H:%M") if photo.taken_at else "Unknown date")
        _meta_row("place", photo.place or "Unknown location")
        _meta_row("camera_alt", photo.camera or "Unknown camera")

        ui.separator()

        # Favorite
        fav_btn = ui.button(
            "Unfavorite" if photo.favorite else "Favorite",
            icon="favorite" if photo.favorite else "favorite_border",
            on_click=lambda: _toggle_fav(fav_btn, photo, repo),
        ).props("outline")

        ui.separator()

        # Tags
        ui.label("Tags").classes("text-xs font-semibold text-gray-400 uppercase")
        tags = tag_repo.tags_for(photo.id)
        TagEditor(photo.id, tags, tag_repo)

        ui.separator()

        # Albums
        ui.label("Albums").classes("text-xs font-semibold text-gray-400 uppercase")
        albums = album_repo.albums_for_photo(photo.id)
        for album in albums:
            ui.chip(album.name, icon="photo_album").props("outline color=teal")

        all_albums = album_repo.list_all()
        if all_albums:
            with ui.select(
                {a.id: a.name for a, _ in all_albums},
                label="Add to album",
                on_change=lambda e: album_repo.add_photo(e.value, photo.id),
            ).classes("w-full"):
                pass


def _meta_row(icon: str, text: str) -> None:
    with ui.row().classes("items-start gap-2"):
        ui.icon(icon, size="xs").classes("text-gray-400 mt-0.5")
        ui.label(text).classes("text-sm text-gray-700")


def _toggle_fav(btn: ui.button, photo, repo) -> None:
    from photomanager.services import photos as svc
    svc.toggle_favorite(photo.id, repo)
    photo.favorite = not photo.favorite
    btn.text = "Unfavorite" if photo.favorite else "Favorite"
    btn.icon = "favorite" if photo.favorite else "favorite_border"
