from __future__ import annotations

import asyncio
from pathlib import Path

import webview
from nicegui import app as ngapp


async def pick_folder() -> Path | None:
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


async def pick_save_path(default_name: str) -> Path | None:
    """Show a native macOS save-file dialog, defaulting to default_name.

    Same native-dialog-then-osascript-fallback shape as pick_folder above.
    """
    mw = ngapp.native.main_window
    if mw is not None:
        try:
            result = await mw.create_file_dialog(
                webview.FileDialog.SAVE, save_filename=default_name
            )
            if result:
                return Path(result if isinstance(result, str) else result[0])
            return None
        except Exception:
            pass

    escaped_name = default_name.replace("\\", "\\\\").replace('"', '\\"')
    try:
        proc = await asyncio.create_subprocess_exec(
            "osascript", "-e",
            f'POSIX path of (choose file name default name "{escaped_name}")',
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await proc.communicate()
        if proc.returncode == 0:
            return Path(stdout.decode().strip())
    except Exception:
        pass

    return None
