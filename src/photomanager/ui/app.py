from __future__ import annotations

from collections.abc import Callable
from importlib.metadata import PackageNotFoundError, version

from nicegui import ui

from photomanager.domain.enums import EmbedderState
from photomanager.domain.faces import Person
from photomanager.services import lifecycle as svc
from photomanager.services.context import create_context
from photomanager.ui import theme
from photomanager.ui.pages.albums import render_albums
from photomanager.ui.pages.grid import render_grid
from photomanager.ui.pages.onboarding import render_onboarding
from photomanager.ui.pages.people import render_people, render_person
from photomanager.ui.pages.print_albums import render_print_albums
from photomanager.ui.pages.print_canvas import render_print_canvas
from photomanager.ui.pages.reconnect import render_reconnect
from photomanager.ui.pages.settings import render_settings
from photomanager.ui.pages.share import render_share

_SIDEBAR_WIDTH = 212

try:
    APP_VERSION = version("piqshelf")
except PackageNotFoundError:
    APP_VERSION = "dev"


def main() -> None:
    ctx = create_context()
    ctx.warm_up_embedder()

    @ui.page("/")
    def index() -> None:
        theme.apply()
        ui.add_head_html(
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
        )
        dark_mode_el = ui.dark_mode(ctx.settings.dark_mode)

        root = ui.row().classes("w-full no-wrap gap-0").style(
            "min-height: 100vh; margin: 0"
        )

        def nav_item(icon: str, label: str, active: bool, on_click: Callable[[], None]) -> None:
            row_classes = "pm-nav-item items-center gap-2 w-full cursor-pointer"
            if active:
                row_classes += " active"
            with ui.row().classes(row_classes).style("padding: 8px 10px").on(
                "click", lambda: on_click()
            ):
                ui.icon(icon, size="xs")
                ui.label(label)

        def render_chrome(active: str) -> ui.column:
            """Persistent sidebar + a content pane; returns the content pane to render into."""
            with root:
                with ui.column().classes("shrink-0 gap-1").style(
                    f"width: {_SIDEBAR_WIDTH}px; background: var(--pm-sidebar-bg); "
                    "border-right: 1px solid var(--pm-border); height: 100vh; "
                    "padding: 18px 10px; overflow-y: auto"
                ):
                    with ui.row().classes("items-center gap-2").style(
                        "padding: 8px 10px 18px"
                    ):
                        ui.element("div").style(
                            "width: 26px; height: 26px; border-radius: 8px; "
                            "background: linear-gradient(180deg, var(--pm-accent-hi), var(--pm-accent)); "
                            "box-shadow: var(--shadow-accent)"
                        )
                        ui.label("PiqShelf").classes("pm-heading")
                        ui.label(f"v{APP_VERSION}").classes("pm-micro").style(
                            "color: var(--pm-text-muted)"
                        )

                    nav_item("photo_library", "Library", active == "library", show_grid)
                    nav_item("groups", "People", active == "people", show_people)
                    nav_item("photo_album", "Albums", active == "albums", show_albums)
                    nav_item(
                        "local_printshop", "Print albums", active == "print", show_print_albums
                    )
                    nav_item("settings", "Settings", active == "settings", show_settings)

                    ui.space()

                    with ui.row().classes("pm-status-card items-center gap-2").style(
                        "padding: 8px 10px; margin: 0 4px"
                    ):
                        ui.element("div").classes("pm-status-dot")
                        ui.label("Synced").classes("pm-caption")

                    ai_status_row = ui.row().classes("pm-status-card items-center gap-2").style(
                        "padding: 8px 10px; margin: 4px 4px 0"
                    )
                    with ai_status_row:
                        ai_dot = ui.element("div").classes("pm-status-dot accent")
                        ai_label = ui.label("AI loading…").classes("pm-caption")

                        def _refresh_ai_status() -> None:
                            state = ctx.embedder_state
                            if state == EmbedderState.READY:
                                ai_label.set_text("AI ready")
                                ai_dot.classes(remove="accent")
                                ai_dot.style("background: var(--pm-ok)")
                            elif state == EmbedderState.UNAVAILABLE:
                                ai_label.set_text("AI unavailable")
                                ai_dot.classes(remove="accent")
                                ai_dot.style("background: var(--pm-text-muted)")
                                if ctx.embedder_error:
                                    ai_status_row.tooltip(ctx.embedder_error)
                            else:
                                ai_label.set_text("AI loading…")

                        _refresh_ai_status()
                        # Timer lives inside the sidebar column, so it's cleaned up
                        # whenever the chrome re-renders on page switch.
                        ui.timer(1.0, _refresh_ai_status)

                content = ui.column().classes("flex-1 min-w-0 gap-0").style(
                    "background: var(--pm-bg); height: 100vh; overflow-y: auto"
                )
            return content

        def show_grid() -> None:
            root.clear()
            content = render_chrome("library")
            with content:
                render_grid(ctx, on_share=lambda ids: show_share(None, ids))

        def show_people() -> None:
            root.clear()
            content = render_chrome("people")
            with content:
                render_people(ctx, on_open=show_person)

        def show_person(person_id: int) -> None:
            root.clear()
            content = render_chrome("people")
            with content:
                render_person(
                    person_id, ctx, on_back=show_people, on_open=show_person, on_share=show_share
                )

        def show_share(person: Person | None, photo_ids: list[int] | None = None) -> None:
            root.clear()
            content = render_chrome("people" if person else "library")
            with content:
                render_share(
                    ctx,
                    on_back=(lambda: show_person(person.id)) if person else show_grid,
                    person=person,
                    photo_ids=photo_ids,
                )

        def show_albums() -> None:
            root.clear()
            content = render_chrome("albums")
            with content:
                render_albums(
                    ctx, on_back=show_grid, on_open_print_canvas=show_print_canvas
                )

        def show_print_albums() -> None:
            root.clear()
            content = render_chrome("print")
            with content:
                render_print_albums(ctx, on_back=show_grid, on_open=show_print_canvas)

        def show_print_canvas(print_album_id: int) -> None:
            root.clear()
            content = render_chrome("print")
            with content:
                render_print_canvas(print_album_id, ctx, on_back=show_print_albums)

        def show_settings() -> None:
            root.clear()
            content = render_chrome("settings")
            with content:
                render_settings(
                    ctx,
                    dark_mode_el,
                    on_back=show_grid,
                    on_change_folder=show_onboarding,
                )

        def show_onboarding() -> None:
            root.clear()
            with root:
                render_onboarding(ctx, on_done=show_grid)

        def show_reconnect() -> None:
            root.clear()
            with root:
                render_reconnect(ctx, on_change_folder=show_onboarding)

        def rebuild_index_and_show_grid() -> None:
            """Source folder is connected but its .piqshelf index is missing
            (e.g. deleted by hand) -- recreate it and kick off a fresh scan
            instead of failing to open a database file that no longer exists."""
            svc.choose_source(ctx.settings.source_path, ctx.settings)  # type: ignore[arg-type]
            repo = ctx.write_repo()
            svc.start_indexing(ctx.settings, repo, ctx.tagger, ctx.runner, ctx.face_finder)
            show_grid()

        def resume_and_show_grid() -> None:
            svc.resume_pending(
                ctx.settings, ctx.write_repo(), ctx.tagger, ctx.runner, ctx.face_finder
            )
            show_grid()

        if ctx.settings.source_path is None:
            show_onboarding()
        elif not svc.source_connected(ctx.settings):
            show_reconnect()
        elif not svc.index_exists(ctx.settings):
            rebuild_index_and_show_grid()
        else:
            resume_and_show_grid()

        def on_reconnected() -> None:
            if svc.index_exists(ctx.settings):
                resume_and_show_grid()
            else:
                rebuild_index_and_show_grid()

        # The folder and whether it was there last time; a newly chosen folder is no reconnection.
        last_seen = [(ctx.settings.source_path, ctx.monitor.is_connected())]

        def check_source() -> None:
            """Runs on the UI's own timer (not a thread) so it may redraw the page."""
            source, connected = ctx.settings.source_path, ctx.monitor.is_connected()
            before, last_seen[0] = last_seen[0], (source, connected)
            if source is None or before[0] != source or before[1] == connected:
                return
            if connected:
                on_reconnected()
            else:
                show_reconnect()

        ui.timer(2.0, check_source)

    ui.run(
        native=True,
        window_size=(1280, 800),
        title=f"PiqShelf v{APP_VERSION}",
        reload=False,
    )


if __name__ in {"__main__", "__mp_main__"}:
    main()
