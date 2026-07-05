from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path

import webview
from nicegui import app as ngapp
from nicegui import ui

from photomanager.services import lifecycle as svc
from photomanager.services.context import AppContext


async def _pick_folder() -> Path | None:
    """Show a native macOS folder picker.

    Tries NiceGUI's async native dialog first (properly integrated with the
    pywebview window). Falls back to osascript when native window is not yet
    available (e.g. browser/non-native mode).
    """
    mw = ngapp.native.main_window
    if mw is not None:
        try:
            result = await mw.create_file_dialog(webview.FileDialog.FOLDER)
            if result:
                return Path(result[0])
            return None
        except Exception:
            pass

    # osascript fallback
    try:
        proc = await asyncio.create_subprocess_exec(
            "osascript", "-e", "POSIX path of (choose folder)",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await proc.communicate()
        if proc.returncode == 0:
            return Path(stdout.decode().strip())
    except Exception:
        pass

    return None


def render_onboarding(ctx: AppContext, on_done: Callable[[], None]) -> None:
    with ui.column().classes("w-full h-screen items-center justify-center gap-8"):
        ui.icon("photo_library", size="xl").classes("text-indigo-500")
        ui.label("Welcome to PiqShelf").classes("text-3xl font-bold text-gray-800")
        ui.label(
            "Point PiqShelf at your photos folder and your library will be ready in minutes."
        ).classes("text-gray-500 text-center max-w-md")

        status_label = ui.label("").classes("text-red-500 text-sm")

        async def pick_folder() -> None:
            folder = await _pick_folder()
            if folder is None:
                return

            try:
                svc.choose_source(folder, ctx.settings)
            except (ValueError, PermissionError) as exc:
                status_label.set_text(str(exc))
                return

            repo = ctx.write_repo()
            svc.start_indexing(ctx.settings, repo, ctx.tagger, ctx.runner)
            on_done()

        ui.button("Choose Photos Folder", on_click=pick_folder).props(
            "color=indigo size=lg"
        )
