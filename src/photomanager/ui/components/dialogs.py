from __future__ import annotations

from collections.abc import Callable, Sequence

from nicegui import ui

from photomanager.ui import theme


async def confirm(title: str, body: str, yes: str) -> bool:
    with ui.dialog() as dlg, ui.column().classes("pm-panel gap-3").style("width: 420px"):
        ui.label(title).classes("pm-heading")
        ui.label(body).classes("pm-body").style("color: var(--pm-text-secondary)")
        with ui.row().classes("w-full justify-end gap-2 mt-2"):
            theme.ghost_button("Cancel", on_click=lambda: dlg.submit(False))
            ui.button(yes, on_click=lambda: dlg.submit(True))
    return bool(await dlg)


async def ask_text(
    title: str, value: str = "", yes: str = "Save", note: str = "", suggestions: Sequence[str] = ()
) -> str | None:
    """What the user typed, or None. Enter saves."""
    with ui.dialog() as dlg, ui.column().classes("pm-panel gap-3").style("width: 420px"):
        ui.label(title).classes("pm-heading")
        field = ui.input(value=value, autocomplete=list(suggestions)).classes("w-full").props(
            f'autofocus aria-label="{title}"'
        )
        if note:
            ui.label(note).classes("pm-caption")

        def save() -> None:
            dlg.submit(" ".join((field.value or "").split()) or None)

        field.on("keydown.enter", save)
        with ui.row().classes("w-full justify-end gap-2 mt-2"):
            theme.ghost_button("Cancel", on_click=lambda: dlg.submit(None))
            ui.button(yes, on_click=save)
    found = await dlg
    return found if isinstance(found, str) else None


async def pick_album(albums: Sequence[tuple[int, str, int]]) -> int | str | None:
    """An album that exists (its id), a new one (its name), or None."""
    with ui.dialog() as dlg, ui.column().classes("pm-panel gap-3").style("width: 400px"):
        ui.label("Add to an album").classes("pm-heading")
        with ui.row().classes("w-full no-wrap gap-2 items-center"):
            field = ui.input(placeholder="Name of a new album").classes("flex-1").props("autofocus")

            def create() -> None:
                name = " ".join((field.value or "").split())
                if name:
                    dlg.submit(name)

            field.on("keydown.enter", create)
            ui.button("Create", on_click=create)
        if albums:
            with ui.element("div").classes("pm-pick").style("width: 100%"):
                for album_id, name, n in albums:
                    with theme.clickable(ui.element("div"), lambda i=album_id: dlg.submit(i)).classes("pm-nav"):
                        ui.icon("photo_album")
                        ui.label(name).classes("name")
                        ui.label(f"{n:,}").classes("count")
        with ui.row().classes("w-full justify-end"):
            theme.ghost_button("Cancel", on_click=lambda: dlg.submit(None))
    found = await dlg
    return found if isinstance(found, (int, str)) else None


def menu_of(build: Callable[[], None], tooltip: str = "More") -> ui.button:
    """A "more" button with a menu."""
    with theme.icon_button("more_horiz").props(f'aria-label="{tooltip}"') as button, ui.menu():
        build()
    return button
