from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from photomanager.services import lifecycle as svc
from photomanager.services.context import AppContext
from photomanager.ui import theme


def render_settings(
    ctx: AppContext,
    dark_mode_el: ui.dark_mode,
    on_back: Callable[[], None],
    on_change_folder: Callable[[], None],
) -> None:
    repo = ctx.write_repo()

    with ui.column().classes("w-full min-h-screen gap-0").style(
        "background: var(--pm-bg)"
    ):
        with ui.row().classes("w-full items-center px-6 py-3 gap-4").style(
            "border-bottom: 1px solid var(--pm-border)"
        ):
            theme.icon_button("arrow_back", on_click=on_back)
            ui.label("Settings").classes("pm-title")

        with ui.column().classes("max-w-lg px-8 py-6 gap-6"):
            # Source folder
            with ui.card().classes("pm-card w-full p-4 gap-3"):
                ui.label("Photos Folder").classes("pm-body-strong")
                ui.label(str(ctx.settings.source_path or "Not set")).classes(
                    "pm-caption font-mono break-all"
                )
                theme.ghost_button("Change Folder", on_click=on_change_folder)

            # Appearance
            with ui.card().classes("pm-card w-full p-4 gap-3"):
                ui.label("Appearance").classes("pm-body-strong")
                ui.label(
                    "Switch between the light and dark Autumn Harvest palettes."
                ).classes("pm-caption")

                def _on_dark_mode_change(e) -> None:  # type: ignore[no-untyped-def]
                    dark_mode_el.value = e.value
                    svc.set_dark_mode(e.value, ctx.settings)

                ui.switch(
                    "Dark mode",
                    value=bool(ctx.settings.dark_mode),
                    on_change=_on_dark_mode_change,
                )

            # Sync
            with ui.card().classes("pm-card w-full p-4 gap-3"):
                ui.label("Library Sync").classes("pm-body-strong")
                ui.label(
                    "Sync Now detects new, moved, and removed photos without a full rescan."
                ).classes("pm-caption")

                def do_sync() -> None:
                    if ctx.settings.source_path is None:
                        ui.notify("No photos folder configured", color="warning")
                        return
                    svc.sync_now(ctx.settings, repo, ctx.tagger, ctx.runner)
                    ui.notify("Sync started", color="positive")

                ui.button("Sync Now", icon="sync", on_click=do_sync)

            # Duplicate report
            with ui.card().classes("pm-card w-full p-4 gap-3"):
                ui.label("Duplicate Report").classes("pm-body-strong")
                duplicates = repo.duplicates()
                if not duplicates:
                    ui.label("No duplicates found.").classes("pm-caption")
                else:
                    ui.label(
                        f"{len(duplicates)} group{'s' if len(duplicates) != 1 else ''} of duplicate files."
                    ).classes("pm-body")
                    with ui.scroll_area().classes("w-full max-h-48"):
                        for group in duplicates:
                            with ui.column().classes("gap-1 py-2").style(
                                "border-bottom: 1px solid var(--pm-border)"
                            ):
                                for photo in group:
                                    ui.label(str(photo.path)).classes(
                                        "pm-caption font-mono"
                                    )

            # Semantic search
            with ui.card().classes("pm-card w-full p-4 gap-3"):
                ui.label("Semantic Search").classes("pm-body-strong")
                ui.label(
                    "Prepare on-device embeddings to enable description-based search."
                ).classes("pm-caption")

                def do_prepare_semantic() -> None:
                    if ctx.settings.source_path is None:
                        ui.notify("No photos folder configured", color="warning")
                        return
                    svc.prepare_semantic_search(
                        ctx.settings,
                        repo,
                        ctx.embedder,
                        ctx.runner,
                        on_done=ctx.invalidate_searcher,
                    )
                    ui.notify("Preparing semantic search…", color="positive")

                ui.button(
                    "Prepare Semantic Search", icon="psychology", on_click=do_prepare_semantic
                )
