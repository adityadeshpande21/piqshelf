from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from photomanager.domain.entities import Photo
from photomanager.domain.faces import Face
from photomanager.services import people as people_svc
from photomanager.services.context import AppContext
from photomanager.ui import theme
from photomanager.ui.components.face_picture import face_picture


def photo_people(
    photo: Photo, ctx: AppContext, on_change: Callable[[], None] | None = None
) -> None:
    """Who is in this photo, with a way to name or correct each face."""
    people = ctx.people_repo()
    box = ui.column().classes("gap-2 w-full")

    def draw() -> None:
        faces = people.faces_in(photo.id)
        pictures = people_svc.face_pictures([f.id for f in faces], ctx.settings) if faces else {}
        box.clear()
        with box:
            if not faces:
                return
            ui.label("People").classes("pm-eyebrow")
            for face in faces:
                with ui.row().classes("items-center gap-2 w-full no-wrap"):
                    face_picture(pictures.get(face.id), 36)
                    ui.label(face.person_name or "Who is this?").classes("pm-body flex-1").style(
                        "overflow-wrap: anywhere"
                        + ("" if face.person_name else "; color: var(--pm-text-muted)")
                    )
                    theme.icon_button(
                        "edit", on_click=lambda _, f=face: ask(f), tooltip="Say who this is"
                    ).props("size=sm")
            ui.separator()

    def changed() -> None:
        draw()
        if on_change:
            on_change()

    def ask(face: Face) -> None:
        with ui.dialog() as dlg, ui.column().classes("pm-panel w-96 gap-4"):
            ui.label("Who is this?").classes("pm-heading")
            pictures = people_svc.face_pictures([face.id], ctx.settings)
            face_picture(pictures.get(face.id), 96, "14px")
            field = ui.input(
                placeholder="Name", autocomplete=[p.name for p in people.named() if p.name]
            ).classes("w-full").props("autofocus")

            def save() -> None:
                if people_svc.name_face(face.id, field.value or "", people) is not None:
                    dlg.close()
                    changed()

            def wrong() -> None:
                if face.person_id is not None:
                    people.refuse(face.id, face.person_id)
                dlg.close()
                changed()

            field.on("keydown.enter", save)
            with ui.row().classes("justify-end gap-2 w-full"):
                if face.person_name:
                    theme.ghost_button(f"Not {face.person_name}", on_click=wrong)
                theme.ghost_button("Cancel", on_click=dlg.close)
                ui.button("Save", on_click=save)
        dlg.open()

    draw()
