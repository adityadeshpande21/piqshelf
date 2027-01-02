from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from photomanager.domain.enums import EmbedderState, JobKind, JobState
from photomanager.services import lifecycle as svc
from photomanager.services import photos as photo_svc
from photomanager.services import sources as sources_svc
from photomanager.services.context import AppContext
from photomanager.ui import theme
from photomanager.ui.components.confirm_dialog import open_confirm_dialog
from photomanager.ui.components.progress_banner import ProgressBanner
from photomanager.ui.native_dialogs import pick_folder


def render_settings(
    ctx: AppContext,
    dark_mode_el: ui.dark_mode,
    on_back: Callable[[], None],
    on_no_folders: Callable[[], None],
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
            _folders_card(ctx, on_no_folders)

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
                    if not any(s.connected for s, _ in sources_svc.list_folders(ctx.settings)):
                        ui.notify("None of your photo folders is connected", color="warning")
                        return
                    svc.sync_now(ctx.settings, repo, ctx.tagger, ctx.runner, ctx.face_finder)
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

                with ui.row().classes("items-center gap-2 w-full"):
                    model_dir_label = ui.label(str(ctx.settings.models_dir)).classes(
                        "pm-caption font-mono break-all flex-1"
                    )

                    async def do_change_models_dir() -> None:
                        folder = await pick_folder()
                        if folder is None:
                            return
                        try:
                            svc.set_models_dir(folder, ctx.settings)
                        except (ValueError, PermissionError) as exc:
                            ui.notify(str(exc), color="warning")
                            return
                        model_dir_label.set_text(str(ctx.settings.models_dir))
                        ctx.reload_embedder()
                        ui.notify(f"Looking for the model in {folder}…")

                    theme.ghost_button("Change Folder", on_click=do_change_models_dir)

                ui.label(
                    "If downloaded manually, place the model's files "
                    "(config.json, *.safetensors, etc.) in a "
                    "'siglip-so400m-patch14-384' subfolder inside this folder."
                ).classes("pm-caption")

                embed_status_label = ui.label("").classes("pm-caption")

                def _embed_status_text() -> str:
                    if ctx.embedder_state == EmbedderState.LOADING:
                        return "AI model loading… the button enables once it's ready."
                    if ctx.embedder_state == EmbedderState.UNAVAILABLE:
                        return ctx.embedder_error or "Semantic search isn't available on this machine."
                    embedded, total = photo_svc.embedding_status(repo)
                    if total == 0:
                        return "No indexed photos yet."
                    if embedded == 0:
                        return f"Not prepared — 0 of {total} photos embedded."
                    if embedded < total:
                        return f"{embedded} of {total} photos embedded."
                    return f"Ready — all {total} photos embedded. Use the description box in Library."

                def do_prepare_semantic() -> None:
                    if not any(s.connected for s, _ in sources_svc.list_folders(ctx.settings)):
                        ui.notify("None of your photo folders is connected", color="warning")
                        return
                    svc.prepare_semantic_search(
                        ctx.settings,
                        repo,
                        ctx.embedder,
                        ctx.runner,
                        on_done=ctx.invalidate_searcher,
                    )
                    ui.notify("Preparing semantic search…", color="positive")

                prepare_btn = ui.button(
                    "Prepare Semantic Search", icon="psychology", on_click=do_prepare_semantic
                )

                def _refresh_embed_status() -> None:
                    embed_status_label.set_text(_embed_status_text())
                    if ctx.embedder_state == EmbedderState.READY:
                        prepare_btn.enable()
                    else:
                        prepare_btn.disable()

                _refresh_embed_status()

                # Poll: keep status/button in step with the model warm-up, and
                # notify with the result when an embed job finishes.
                last_embed_state: list[JobState | None] = [None]

                def _tick() -> None:
                    _refresh_embed_status()
                    progress = svc.job_status(ctx.runner)
                    if progress.kind != JobKind.EMBED:
                        return
                    if (
                        progress.state == JobState.DONE
                        and last_embed_state[0] in (JobState.RUNNING, JobState.QUEUED)
                    ):
                        embedded, total = photo_svc.embedding_status(repo)
                        errors = f" ({progress.error_count} failed)" if progress.error_count else ""
                        ui.notify(
                            f"Semantic search ready — {embedded} of {total} photos embedded{errors}",
                            color="positive",
                        )
                    last_embed_state[0] = progress.state

                ui.timer(2.0, _tick)


def _folders_card(ctx: AppContext, on_no_folders: Callable[[], None]) -> None:
    """Every photo folder in the library, and where the library itself is."""
    with ui.card().classes("pm-card w-full p-4 gap-3"):
        ui.label("Photo Folders").classes("pm-body-strong")
        rows = ui.column().classes("w-full gap-3")
        with ui.row().classes("items-center gap-2"):
            theme.ghost_button("Add a folder", icon="create_new_folder", on_click=lambda: add())
        ui.separator()
        ui.label(
            "Names, faces, tags, albums and prints are kept on this Mac, in one library for all "
            "folders. A copy is made every day. If you use Time Machine, it includes them too."
        ).classes("pm-caption")
        ui.label(str(ctx.settings.db_path)).classes("pm-caption font-mono break-all")

    def draw() -> None:
        rows.clear()
        with rows:
            for source, count in sources_svc.list_folders(ctx.settings):
                with ui.row().classes("w-full items-center gap-3 no-wrap"):
                    ui.icon("folder" if source.connected else "link_off", size="sm").style(
                        f"color: var({'--pm-accent' if source.connected else '--pm-text-muted'})"
                    )
                    with ui.column().classes("flex-1 min-w-0 gap-0"):
                        ui.label(source.label).classes("pm-body").style("overflow-wrap: anywhere")
                        state = "" if source.connected else ", not connected"
                        ui.label(f"{count:,} photos{state}").classes("pm-caption")
                        ui.label(str(source.path)).classes("pm-caption font-mono break-all")
                    ui.button(
                        "Remove", on_click=lambda _, i=source.id, n=source.label: remove(i, n)
                    ).classes(remove="pm-btn", add="pm-btn-sm")

    async def add() -> None:
        folder = await pick_folder()
        if folder is None:
            return
        try:
            source = sources_svc.add_folder(folder, ctx.settings)
        except (ValueError, PermissionError) as exc:
            ui.notify(str(exc), color="warning")
            return
        if ctx.runner.is_running():
            ui.notify(f"{source.label} is next, once the current scan is done")
        svc.resume_pending(ctx.settings, ctx.write_repo(), ctx.tagger, ctx.runner, ctx.face_finder)
        draw()

    def remove(source_id: int, label: str) -> None:
        def yes() -> None:
            if ctx.runner.is_running():
                ui.notify("PiqShelf is still scanning. Try again when it's done.", color="warning")
                return
            sources_svc.remove_folder(source_id, ctx.settings)
            ctx.invalidate_searcher()
            if sources_svc.list_folders(ctx.settings):
                draw()
            else:
                on_no_folders()

        open_confirm_dialog(
            title=f"Remove {label}?",
            body="PiqShelf forgets the tags, albums, favorites and names in these photos. "
            "The photos themselves stay where they are.",
            confirm_label="Remove folder",
            on_confirm=yes,
        )

    draw()
