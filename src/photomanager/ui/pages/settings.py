from __future__ import annotations

from nicegui import ui

from photomanager.services import lifecycle as svc
from photomanager.services.context import AppContext


def render_settings(ctx: AppContext, on_back: object, on_change_folder: object) -> None:
    repo = ctx.write_repo()

    with ui.column().classes("w-full min-h-screen bg-white"):
        with ui.row().classes("w-full items-center px-6 py-3 border-b gap-4"):
            ui.button(icon="arrow_back", on_click=on_back).props("flat round")
            ui.label("Settings").classes("text-xl font-bold text-indigo-600")

        with ui.column().classes("max-w-lg px-8 py-6 gap-6"):
            # Source folder
            with ui.card().classes("w-full p-4 gap-3"):
                ui.label("Photos Folder").classes("font-semibold")
                ui.label(str(ctx.settings.source_path or "Not set")).classes(
                    "text-sm text-gray-500 font-mono break-all"
                )
                ui.button("Change Folder", on_click=on_change_folder).props("outline")

            # Sync
            with ui.card().classes("w-full p-4 gap-3"):
                ui.label("Library Sync").classes("font-semibold")
                ui.label(
                    "Sync Now detects new, moved, and removed photos without a full rescan."
                ).classes("text-sm text-gray-500")

                def do_sync() -> None:
                    if ctx.settings.source_path is None:
                        ui.notify("No photos folder configured", color="warning")
                        return
                    svc.sync_now(ctx.settings, repo, ctx.tagger, ctx.runner)
                    ui.notify("Sync started", color="positive")

                ui.button("Sync Now", icon="sync", on_click=do_sync)

            # Duplicate report
            with ui.card().classes("w-full p-4 gap-3"):
                ui.label("Duplicate Report").classes("font-semibold")
                duplicates = repo.duplicates()
                if not duplicates:
                    ui.label("No duplicates found.").classes("text-sm text-gray-500")
                else:
                    ui.label(
                        f"{len(duplicates)} group{'s' if len(duplicates) != 1 else ''} of duplicate files."
                    ).classes("text-sm text-gray-700")
                    with ui.scroll_area().classes("w-full max-h-48"):
                        for group in duplicates:
                            with ui.column().classes("gap-1 py-2 border-b"):
                                for photo in group:
                                    ui.label(str(photo.path)).classes(
                                        "text-xs text-gray-500 font-mono"
                                    )

            # Phase 2 placeholder
            with ui.card().classes("w-full p-4 gap-3 opacity-50"):
                ui.label("Semantic Search").classes("font-semibold")
                ui.label(
                    "Prepare on-device embeddings to enable description-based search. Available in Phase 2."
                ).classes("text-sm text-gray-500")
                ui.button("Prepare Semantic Search", icon="psychology").props(
                    "outline disable"
                )
