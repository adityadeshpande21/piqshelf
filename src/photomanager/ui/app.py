from __future__ import annotations

from nicegui import ui

from photomanager.services import lifecycle as svc
from photomanager.services.context import create_context
from photomanager.ui.pages.albums import render_albums
from photomanager.ui.pages.grid import render_grid
from photomanager.ui.pages.onboarding import render_onboarding
from photomanager.ui.pages.reconnect import render_reconnect
from photomanager.ui.pages.settings import render_settings


def main() -> None:
    ctx = create_context()

    @ui.page("/")
    def index() -> None:
        ui.add_head_html(
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
        )

        page_container = ui.column().classes("w-full")

        def show_grid() -> None:
            page_container.clear()
            with page_container:
                render_grid(ctx, on_albums=show_albums, on_settings=show_settings)

        def show_onboarding() -> None:
            page_container.clear()
            with page_container:
                render_onboarding(ctx, on_done=show_grid)

        def show_reconnect() -> None:
            page_container.clear()
            with page_container:
                render_reconnect(ctx, on_change_folder=show_onboarding)

        def show_albums() -> None:
            page_container.clear()
            with page_container:
                render_albums(ctx, on_back=show_grid)

        def show_settings() -> None:
            page_container.clear()
            with page_container:
                render_settings(ctx, on_back=show_grid, on_change_folder=show_onboarding)

        if ctx.settings.source_path is None:
            show_onboarding()
        elif svc.source_connected(ctx.settings):
            show_grid()
        else:
            show_reconnect()

        ctx.monitor.watch(
            on_lost=lambda: ui.run_sync(show_reconnect),
            on_back=lambda: ui.run_sync(show_grid),
        )

    ui.run(
        native=True,
        window_size=(1280, 800),
        title="PiqShelf",
        reload=False,
    )


if __name__ in {"__main__", "__mp_main__"}:
    main()
