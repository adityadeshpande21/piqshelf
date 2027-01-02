"""One photo over the whole window, with what is known about it beside it."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from nicegui import ui

from photomanager.domain.entities import Photo, Tag
from photomanager.domain.enums import TagSource
from photomanager.services import events as events_svc
from photomanager.services import people as people_svc
from photomanager.services import photos as photo_svc
from photomanager.services import share as share_svc
from photomanager.services import sources as sources_svc
from photomanager.services import tags as tags_svc
from photomanager.services.views import View
from photomanager.ui import theme
from photomanager.ui.components.dialogs import pick_album
from photomanager.ui.components.face_picture import face_picture
from photomanager.ui.components.photo_wall import PhotoViewer, PhotoWall

if TYPE_CHECKING:
    from photomanager.ui.shell import Shell


def open_viewer(
    shell: Shell, view: View, index: int, wall: PhotoWall | None = None, on_close: Callable[[], None] | None = None
) -> None:
    from photomanager.ui.shell import Place

    ctx = shell.ctx
    repo = ctx.write_repo()
    tags, albums, people = ctx.tag_repo(repo), ctx.album_repo(repo), ctx.people_repo(repo)
    now: list[Photo | None] = [None]
    changed = [False]

    def close() -> None:
        viewer.delete()
        repo._conn.close()
        if changed[0] and on_close is not None:
            on_close()

    def leave(place: Place) -> None:
        close()
        shell.go(place)

    def show(photo_id: int) -> None:
        now[0] = repo.get(photo_id)
        draw()

    def favorite() -> None:
        photo = now[0]
        if photo is not None:
            photo.favorite = photo_svc.toggle_favorite(photo.id, repo)
            if wall is not None and not wall.is_deleted:
                wall.set_favorite(photo.id, photo.favorite)
            draw()

    def reveal() -> None:
        if now[0] is not None and not share_svc.reveal(now[0].path):
            ui.notify("This photo's drive isn't connected")

    with shell.overlay:
        viewer = PhotoViewer(view, index, on_show=show, on_close=close, on_favorite=favorite)
    with viewer:
        panel = ui.column().classes("w-full gap-4 p-5")

    def draw() -> None:
        photo = now[0]
        panel.clear()
        if photo is None:
            return
        with panel:
            with ui.row().classes("w-full items-center gap-0 no-wrap").style("margin: -6px -6px 0"):
                theme.icon_button(
                    "favorite" if photo.favorite else "favorite_border", on_click=favorite,
                    tooltip="Remove from favourites" if photo.favorite else "Add to favourites",
                ).style("color: var(--pm-favorite) !important" if photo.favorite else "")
                theme.icon_button("ios_share", on_click=lambda: share([photo.id]), tooltip="Share")
                theme.icon_button("folder_open", on_click=reveal, tooltip="Show in Finder")
                ui.space()
                theme.icon_button("close", on_click=close, tooltip="Close")
            _about(photo)
            _people(photo)
            _tags(photo)
            _albums(photo)

    def share(ids: list[int]) -> None:
        close()
        shell.pages["share"](shell, ids)

    def _about(photo: Photo) -> None:
        with ui.column().classes("w-full gap-3"):
            if photo.taken_at:
                day = photo.taken_at
                with _fact("calendar_today"):
                    ui.label(f"{day:%A}, {day.day} {day:%B %Y}").classes("pm-body-strong")
                    if (day.hour, day.minute, day.second) != (12, 0, 0):
                        ui.label(f"{day:%H:%M}").classes("pm-caption")
            event = events_svc.event_of(photo.id, ctx.settings)
            if event is not None:
                with _fact("celebration"):
                    theme.link(event.name, on_click=lambda: leave(Place("event", event.id))).classes("pm-wrap text-left")
            if photo.place:
                with _fact("place"):
                    ui.label(photo.place).classes("pm-wrap")
            found = sources_svc.locate_photo(photo.id, ctx.settings)
            if found is not None:
                source, rel = found
                with _fact("folder"):
                    theme.link(
                        " / ".join([source.label, *rel.rstrip("/").split("/")]) if rel else source.label,
                        on_click=lambda: leave(Place("folder", source.id, rel)),
                    ).classes("pm-wrap text-left")
                    size = f"{photo.width:,} × {photo.height:,}, " if photo.width and photo.height else ""
                    ui.label(photo.filename).classes("pm-caption pm-wrap")
                    ui.label(f"{size}{photo.filesize / 1e6:.1f} MB").classes("pm-caption")
                    for raw in photo_svc.raw_files_of(photo, ctx.read_repo()):
                        ui.label(f"Its RAW file {raw.name} is kept too").classes("pm-caption pm-wrap")
            if photo.camera:
                with _fact("photo_camera"):
                    ui.label(photo.camera).classes("pm-wrap")

    def _people(photo: Photo) -> None:
        faces = people.faces_in(photo.id)
        if not faces:
            return
        pictures = people_svc.face_pictures([f.id for f in faces], ctx.settings)
        names = [p.name for p in people.named() if p.name]
        with ui.element("div").classes("pm-part"):
            ui.label("People").classes("pm-eyebrow")
            for face in faces:
                row = ui.row().classes("w-full items-center gap-3 no-wrap")

                def read(row: ui.row = row, face=face) -> None:  # type: ignore[no-untyped-def]
                    row.clear()
                    with row:
                        face_picture(pictures.get(face.id), 38)
                        if face.person_name:
                            theme.link(
                                face.person_name, on_click=lambda: leave(Place("person", face.person_id or 0))
                            ).classes("flex-1 pm-wrap text-left").props("align=left")
                        else:
                            ui.label("Who is this?").classes("flex-1").style("color: var(--pm-text-muted)")
                        theme.icon_button("edit", on_click=lambda: edit(row, face), tooltip="Say who this is", small=True)

                def edit(row: ui.row, face, read=read) -> None:  # type: ignore[no-untyped-def]
                    def save() -> None:
                        if people_svc.name_face(face.id, field.value or "", people) is not None:
                            changed[0] = True
                            draw()

                    def wrong() -> None:
                        people.refuse(face.id, face.person_id)
                        changed[0] = True
                        draw()

                    row.clear()
                    with row:
                        face_picture(pictures.get(face.id), 38)
                        with ui.column().classes("flex-1 gap-1"):
                            field = ui.input(placeholder="Name", autocomplete=names).classes("w-full").props("autofocus")
                            field.on("keydown.enter", save).on("keydown.esc.stop", lambda: read())
                            with ui.row().classes("gap-2"):
                                theme.small_button("Save", on_click=save)
                                if face.person_name:
                                    theme.small_button(f"Not {face.person_name}", on_click=wrong)

                read()

    def _tags(photo: Photo) -> None:
        with ui.element("div").classes("pm-part"):
            ui.label("Tags").classes("pm-eyebrow")
            with ui.row().classes("gap-2"):
                for tag in tags.tags_for(photo.id):
                    mine = tags.source_for(photo.id, tag.id) is TagSource.MANUAL
                    _tag(photo, tag, mine)
            field = ui.input(placeholder="Add a tag", autocomplete=[t.name for t in tags.every()]).classes("w-full")

            def add() -> None:
                name = (field.value or "").strip()
                if name:
                    tags_svc.apply([photo.id], [name], [], tags)
                    changed[0] = True
                    draw()

            field.on("keydown.enter", add)

    def _tag(photo: Photo, tag: Tag, mine: bool) -> None:
        def wrong() -> None:
            tags_svc.answer(tag.id, photo.id, False, tags)
            changed[0] = True
            draw()

        with ui.element("span").classes("pm-tag mine" if mine else "pm-tag") as chip:
            ui.label(tag.name).classes("cursor-pointer").on("click", lambda: leave(Place("tag", tag.id)))
            with ui.element("button").props(f'aria-label="Remove {tag.name}"').on("click", wrong):
                ui.icon("close")
        chip.tooltip("You added this" if mine else "PiqShelf added this. Remove it if it's wrong; it won't come back.").props("delay=600")

    def _albums(photo: Photo) -> None:
        async def add() -> None:
            picked = await pick_album([(a.id, a.name, n) for a, n in albums.list_all()])
            if picked is not None:
                album_id = albums.create(picked).id if isinstance(picked, str) else picked
                photo_svc.add_to_album(album_id, [photo.id], albums)
                draw()

        with ui.element("div").classes("pm-part"):
            ui.label("Albums").classes("pm-eyebrow")
            for album in albums.albums_for_photo(photo.id):
                theme.link(album.name, on_click=lambda _, a=album: leave(Place("album", a.id))).classes("self-start")
            theme.small_button("Add to an album", icon="add", on_click=add).classes("self-start")


def _fact(icon: str) -> ui.column:
    with ui.element("div").classes("pm-fact"):
        ui.icon(icon)
        return ui.column().classes("gap-0 items-start").style("min-width: 0; flex: 1")
