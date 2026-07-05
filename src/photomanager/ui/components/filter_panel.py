from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

from nicegui import ui

from photomanager.search.filters import DateRange, FilterSet


class FilterPanel:
    """Four filter chips (Date, Place, Tag, Camera) that live in the grid header."""

    def __init__(
        self,
        repo: Any,
        tag_repo: Any,
        on_filter_change: Callable[[FilterSet], None],
    ) -> None:
        self._repo = repo
        self._tag_repo = tag_repo
        self._on_change = on_filter_change
        self._filters = FilterSet()
        self._render()

    def _render(self) -> None:
        with ui.row().classes("items-center gap-2 flex-wrap"):
            self._render_date_chip()
            self._render_place_chip()
            self._render_tag_chip()
            self._render_camera_chip()
            self._fav_chip = ui.chip(
                "Favorites",
                icon="favorite",
                selectable=True,
                on_value_change=self._toggle_favorites,
            ).props("outline")
            self._count_label = ui.label("").classes("text-sm text-gray-400 ml-2")

    # ── Date ──────────────────────────────────────────────────────────────────

    def _render_date_chip(self) -> None:
        with ui.button("Date", icon="calendar_month").props("outline"), ui.menu(), ui.column().classes("p-4 gap-3 w-64"):
            ui.label("Date range").classes("font-semibold")
            self._date_start = ui.date(on_change=self._apply_date).classes("w-full")
            self._date_end = ui.date(on_change=self._apply_date).classes("w-full")
            ui.button("Clear", on_click=self._clear_date).props("flat dense")

    def _apply_date(self) -> None:
        start = self._date_start.value
        end = self._date_end.value
        self._filters.date_range = DateRange(
            start=date.fromisoformat(start) if start else None,
            end=date.fromisoformat(end) if end else None,
        )
        self._emit()

    def _clear_date(self) -> None:
        self._filters.date_range = None
        self._date_start.value = None
        self._date_end.value = None
        self._emit()

    # ── Place ─────────────────────────────────────────────────────────────────

    def _render_place_chip(self) -> None:
        places = self._unique_places()
        with ui.button("Place", icon="place").props("outline"), ui.menu(), ui.column().classes("p-2 w-48"):
            for place in places[:20]:
                p = place
                ui.item(p, on_click=lambda _, p=p: self._set_place(p))
            ui.separator()
            ui.item("Clear", on_click=lambda: self._set_place(None))

    def _unique_places(self) -> list[str]:
        rows = self._repo._conn.execute(
            "SELECT DISTINCT place FROM photo WHERE place IS NOT NULL AND status='indexed' ORDER BY place"
        ).fetchall()
        return [r["place"] for r in rows]

    def _set_place(self, place: str | None) -> None:
        self._filters.place = place
        self._emit()

    # ── Tag ───────────────────────────────────────────────────────────────────

    def _render_tag_chip(self) -> None:
        tags = self._tag_repo.all_tags()
        with ui.button("Tag", icon="label").props("outline"), ui.menu(), ui.column().classes("p-2 w-48 max-h-64 overflow-y-auto"):
            for tag, count in tags[:30]:
                t = tag
                ui.item(f"{t.name} ({count})", on_click=lambda _, t=t: self._toggle_tag(t.name))
            ui.separator()
            ui.item("Clear tags", on_click=self._clear_tags)

    def _toggle_tag(self, name: str) -> None:
        if name in self._filters.tags:
            self._filters.tags.remove(name)
        else:
            self._filters.tags.append(name)
        self._emit()

    def _clear_tags(self) -> None:
        self._filters.tags.clear()
        self._emit()

    # ── Camera ────────────────────────────────────────────────────────────────

    def _render_camera_chip(self) -> None:
        cameras = self._unique_cameras()
        with ui.button("Camera", icon="camera_alt").props("outline"), ui.menu(), ui.column().classes("p-2 w-56"):
            for camera in cameras[:20]:
                c = camera
                ui.item(c, on_click=lambda _, c=c: self._set_camera(c))
            ui.separator()
            ui.item("Clear", on_click=lambda: self._set_camera(None))

    def _unique_cameras(self) -> list[str]:
        rows = self._repo._conn.execute(
            "SELECT DISTINCT camera FROM photo WHERE camera IS NOT NULL AND status='indexed' ORDER BY camera"
        ).fetchall()
        return [r["camera"] for r in rows]

    def _set_camera(self, camera: str | None) -> None:
        self._filters.camera = camera
        self._emit()

    # ── Favorites ─────────────────────────────────────────────────────────────

    def _toggle_favorites(self, e: object) -> None:
        self._filters.favorite_only = getattr(e, "value", False)
        self._emit()

    # ── Emit ──────────────────────────────────────────────────────────────────

    def _emit(self) -> None:
        self._on_change(self._filters)
