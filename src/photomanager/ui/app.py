from __future__ import annotations

import os
from collections.abc import Callable
from importlib.metadata import PackageNotFoundError, version

from nicegui import app, run, ui

from photomanager.services import sources as sources_svc
from photomanager.services.context import create_context
from photomanager.ui import media, theme
from photomanager.ui.pages import (
    albums,
    events,
    people,
    photos,
    print_albums,
    settings,
    share,
    tags,
    welcome,
)
from photomanager.ui.shell import Place, Shell

try:
    APP_VERSION = version("piqshelf")
except PackageNotFoundError:
    APP_VERSION = "dev"

PAGES: dict[str, Callable[..., None]] = {
    "photos": photos.all_photos,
    "folder": photos.folder,
    "events": events.events,
    "event": events.event,
    "people": people.people,
    "person": people.person,
    "tags": tags.tags,
    "tag": tags.tag,
    "albums": albums.albums,
    "album": albums.album,
    "prints": print_albums.prints,
    "print": print_albums.print_canvas,
    "settings": settings.settings,
    "welcome": welcome.welcome,
    "share": share.share,
}


def main() -> None:
    ctx = create_context()
    media.install(ctx)
    checked = [False]

    @ui.page("/")
    def index() -> None:
        theme.apply()
        shell = Shell(ctx, ui.dark_mode(ctx.settings.dark_mode))
        shell.pages = PAGES
        shell.load()
        if not checked[0]:
            checked[0] = True
            ctx.work.check()  # new photos since last time, and work that was cut short
        shell.go(Place.read(ctx.settings.last_place) if shell.sources() else Place("welcome"), remember=False)

        async def drives() -> None:
            """Notices drives that come and go."""
            if await run.io_bound(sources_svc.refresh, ctx.settings, ctx.monitor):
                ctx.work.check()
                await shell.refresh()
                if shell.place.kind in ("photos", "folder", "event", "person", "tag", "album"):
                    shell.again()

        ui.timer(2.0, drives)

    app.on_shutdown(lambda: ctx.runner.stop_all(wait=3.0))
    ui.run(
        native=True,
        window_size=(1360, 860),
        title="PiqShelf",
        reload=False,
        reconnect_timeout=30,
        show_welcome_message=os.environ.get("PIQSHELF_DEBUG") == "1",
    )


if __name__ in {"__main__", "__mp_main__"}:
    main()
