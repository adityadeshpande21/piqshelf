from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from photomanager.domain.enums import JobKind, JobState
from photomanager.services import lifecycle as svc
from photomanager.services import photos as photo_svc
from photomanager.services.context import AppContext
from photomanager.ui import theme
from photomanager.ui.components.progress_banner import ProgressBanner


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

        # Jobs started from this page (sync, embed) report progress right here.
        ProgressBanner(ctx.runner)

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

                embed_status_label = ui.label("").classes("pm-caption")

                def _embed_status_text() -> str:
                    embedded, total = photo_svc.embedding_status(repo)
                    if total == 0:
                        return "No indexed photos yet."
                    if embedded == 0:
                        return f"Not prepared — 0 of {total} photos embedded."
                    if embedded < total:
                        return f"{embedded} of {total} photos embedded."
                    return f"Ready — all {total} photos embedded. Use the description box in Library."

                def _refresh_embed_status() -> None:
                    embed_status_label.set_text(_embed_status_text())

                _refresh_embed_status()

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

                # Watch the embed job; on completion, refresh the status line and
                # tell the user what was produced.
                last_embed_state: list[JobState | None] = [None]

                def _watch_embed_job() -> None:
                    progress = svc.job_status(ctx.runner)
                    if progress.kind != JobKind.EMBED:
                        return
                    if (
                        progress.state == JobState.DONE
                        and last_embed_state[0] in (JobState.RUNNING, JobState.QUEUED)
                    ):
                        _refresh_embed_status()
                        embedded, total = photo_svc.embedding_status(repo)
                        errors = f" ({progress.error_count} failed)" if progress.error_count else ""
                        ui.notify(
                            f"Semantic search ready — {embedded} of {total} photos embedded{errors}",
                            color="positive",
                        )
                    last_embed_state[0] = progress.state

                ui.timer(2.0, _watch_embed_job)
