from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from nicegui import ui
from nicegui.events import GenericEventArguments, ValueChangeEventArguments

from photomanager.domain.entities import Photo, Placement
from photomanager.domain.enums import FitMode
from photomanager.ui import theme

_PREVIEW_WIDTH_PX = 420


@dataclass
class _AdjustState:
    pan_x: float
    pan_y: float
    zoom: float
    rotation: int
    fit_mode: FitMode


def open_adjust_dialog(
    placement: Placement,
    photo: Photo,
    slot,  # SlotRect-shaped (only .w/.h used, for the preview's aspect ratio)
    print_repo,  # PrintAlbumRepository -- untyped here since ui/ mustn't import data/ directly
    on_done: Callable[[], None],
) -> None:
    """Crop-adjustment overlay for a filled slot: pan by drag, zoom via
    slider, rotate 90 degrees, fill-vs-fit toggle. The live preview is a CSS
    approximation of renderer.py's real PIL crop math (object-fit/transform
    vs. crop-then-resize) -- not pixel-identical, but the rendered PDF is
    always ground truth. Pan/zoom controls only affect fill mode, matching
    the renderer: fit mode always centers the whole photo, ignoring them."""
    state = _AdjustState(
        pan_x=placement.pan_x,
        pan_y=placement.pan_y,
        zoom=placement.zoom,
        rotation=placement.rotation,
        fit_mode=placement.fit_mode,
    )
    box_w = _PREVIEW_WIDTH_PX
    box_h = _PREVIEW_WIDTH_PX * slot.h / slot.w
    drag = {"active": False, "start_x": 0.0, "start_y": 0.0, "start_pan_x": 0.5, "start_pan_y": 0.5}

    with ui.dialog() as dlg:
        dlg.open()
        with ui.column().classes("pm-panel gap-4"):
            ui.label("Adjust photo").classes("pm-heading")

            with ui.element("div").style(
                f"width: {box_w}px; height: {box_h}px; overflow: hidden; "
                "position: relative; border-radius: 6px; background: var(--pm-track);"
            ):
                img = ui.image(photo.thumb_path or str(photo.path))

            pan_row = ui.row().classes("w-full")
            zoom_row = ui.row().classes("w-full")

            def _apply_preview() -> None:
                fit = state.fit_mode == FitMode.FIT
                object_fit = "contain" if fit else "cover"
                object_position = (
                    "center" if fit else f"{state.pan_x * 100}% {state.pan_y * 100}%"
                )
                scale = 1.0 if fit else state.zoom
                img.style(
                    f"width: 100%; height: 100%; object-fit: {object_fit}; "
                    f"object-position: {object_position}; "
                    f"transform: rotate({state.rotation}deg) scale({scale});"
                )
                pan_row.set_visibility(not fit)
                zoom_row.set_visibility(not fit)

            def _on_mousedown(e: GenericEventArguments) -> None:
                if state.fit_mode == FitMode.FIT:
                    return
                args = e.args or {}
                drag["active"] = True
                drag["start_x"] = args.get("clientX", 0)
                drag["start_y"] = args.get("clientY", 0)
                drag["start_pan_x"] = state.pan_x
                drag["start_pan_y"] = state.pan_y

            def _on_mousemove(e: GenericEventArguments) -> None:
                if not drag["active"]:
                    return
                args = e.args or {}
                dx = args.get("clientX", 0) - drag["start_x"]
                dy = args.get("clientY", 0) - drag["start_y"]

                width = photo.width or box_w
                height = photo.height or box_h
                scale = max(box_w / width, box_h / height)
                overflow_x = max(width * scale - box_w, 0)
                overflow_y = max(height * scale - box_h, 0)

                pan_x = (
                    drag["start_pan_x"] - dx / overflow_x if overflow_x else drag["start_pan_x"]
                )
                pan_y = (
                    drag["start_pan_y"] - dy / overflow_y if overflow_y else drag["start_pan_y"]
                )
                state.pan_x = min(max(pan_x, 0.0), 1.0)
                state.pan_y = min(max(pan_y, 0.0), 1.0)
                _apply_preview()

            def _on_mouseup(_: GenericEventArguments) -> None:
                drag["active"] = False

            img.on("mousedown", _on_mousedown, args=["clientX", "clientY"])
            img.on("mousemove", _on_mousemove, args=["clientX", "clientY"], throttle=0.05)
            img.on("mouseup", _on_mouseup)
            img.on("mouseleave", _on_mouseup)

            with pan_row:
                ui.label("Drag the photo above to pan.").classes("pm-caption")

            with zoom_row:
                ui.icon("zoom_in", size="xs")

                def _on_zoom(e: ValueChangeEventArguments[float]) -> None:
                    state.zoom = e.value
                    _apply_preview()

                ui.slider(
                    min=1.0, max=3.0, step=0.05, value=state.zoom, on_change=_on_zoom
                ).classes("w-full")

            with ui.row().classes("items-center gap-3 w-full"):
                def _rotate() -> None:
                    state.rotation = (state.rotation + 90) % 360
                    _apply_preview()

                theme.icon_button("rotate_90_degrees_ccw", on_click=_rotate, tooltip="Rotate 90°")

                def _toggle_fit(e: ValueChangeEventArguments[bool]) -> None:
                    state.fit_mode = FitMode.FIT if e.value else FitMode.FILL
                    _apply_preview()

                ui.switch(
                    "Fit with border",
                    value=(state.fit_mode == FitMode.FIT),
                    on_change=_toggle_fit,
                )

            _apply_preview()

            with ui.row().classes("justify-end gap-2 w-full"):
                theme.ghost_button("Cancel", on_click=dlg.close)

                def _done() -> None:
                    print_repo.update_placement(
                        placement.id,
                        fit_mode=state.fit_mode,
                        rotation=state.rotation,
                        pan_x=state.pan_x,
                        pan_y=state.pan_y,
                        zoom=state.zoom,
                    )
                    dlg.close()
                    on_done()

                ui.button("Done", on_click=_done)
