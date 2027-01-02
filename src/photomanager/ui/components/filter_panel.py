from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

from nicegui import ui

from photomanager.search.filters import DateRange, FilterSet


class FilterPanel:
    """Filter chips (Date, People, Place, Tag, Camera) that live in the grid header."""

    def __init__(
        self,
        repo: Any,
        tag_repo: Any,
        on_filter_change: Callable[[FilterSet], None],
        people_repo: Any = None,
    ) -> None:
        self._people_repo = people_repo
        self._repo = repo
        self._tag_repo = tag_repo
        self._on_change = on_filter_change
        self._filters = FilterSet()
        self._render()

    def _render(self) -> None:
        with ui.row().classes("items-center gap-2 flex-wrap"):
            self._render_date_chip()
            self._render_people_chip()
            self._render_place_chip()
            self._render_tag_chip()
            self._render_camera_chip()
            self._fav_chip = ui.chip(
                "Favorites",
                icon="favorite",
                selectable=True,
                on_selection_change=self._toggle_favorites,
            )
            self._render_semantic_input()
            self._count_label = ui.label("").classes("pm-caption ml-2")

    # ── Semantic (description) search ────────────────────────────────────────

    def _render_semantic_input(self) -> None:
        self._semantic_input = (
            ui.input(placeholder="Search by description…")
            .classes("w-56")
            .props("clearable")
        )
        self._semantic_input.on("keydown.enter", self._apply_semantic)
        self._semantic_input.on("clear", self._apply_semantic)

    def _apply_semantic(self) -> None:
        text = (self._semantic_input.value or "").strip()
        self._filters.semantic_query = text or None
        self._emit()

    def _chip_button(self, text: str, icon: str) -> ui.button:
        return ui.button(text, icon=icon).classes(remove="pm-btn", add="pm-chip")

    @staticmethod
    def _set_active(button: ui.button, active: bool) -> None:
        if active:
            button.classes(add="on")
        else:
            button.classes(remove="on")

    # ── Date ──────────────────────────────────────────────────────────────────

    def _render_date_chip(self) -> None:
        self._date_btn = self._chip_button("Date", "calendar_month")
        with self._date_btn, ui.menu(), ui.column().classes("p-4 gap-3 w-64"):
            ui.label("Date range").classes("pm-body-strong")
            self._date_start = ui.date(on_change=self._apply_date).classes("w-full")
            self._date_end = ui.date(on_change=self._apply_date).classes("w-full")
            ui.button("Clear", on_click=self._clear_date).classes(
                remove="pm-btn", add="pm-btn-ghost"
            )

    def _apply_date(self) -> None:
        start = self._date_start.value
        end = self._date_end.value
        self._filters.date_range = DateRange(
            start=date.fromisoformat(start) if start else None,
            end=date.fromisoformat(end) if end else None,
        )
        self._set_active(self._date_btn, self._filters.date_range is not None)
        self._emit()

    def _clear_date(self) -> None:
        self._filters.date_range = None
        self._date_start.value = None
        self._date_end.value = None
        self._set_active(self._date_btn, False)
        self._emit()

    # ── People ────────────────────────────────────────────────────────────────

    def _render_people_chip(self) -> None:
        people = self._people_repo.named() if self._people_repo is not None else []
        if not people:
            return
        self._people_btn = self._chip_button("People", "group")
        with self._people_btn, ui.menu(), ui.column().classes("p-2 w-56 max-h-80 overflow-y-auto"):
            ui.label("Choose two or more to find photos of them together.").classes("pm-caption px-2")
            for person in people:
                ui.checkbox(
                    f"{person.name} ({person.photo_count})",
                    on_change=lambda e, i=person.id: self._toggle_person(i, e.value),
                ).classes("w-full")

    def _toggle_person(self, person_id: int, on: bool) -> None:
        chosen = [p for p in self._filters.people if p != person_id]
        self._filters.people = [*chosen, person_id] if on else chosen
        self._set_active(self._people_btn, bool(self._filters.people))
        self._emit()

    # ── Place ─────────────────────────────────────────────────────────────────

    def _render_place_chip(self) -> None:
        places = self._unique_places()
        self._place_btn = self._chip_button("Place", "place")
        with self._place_btn, ui.menu(), ui.column().classes("p-2 w-48"):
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
        self._set_active(self._place_btn, place is not None)
        self._emit()

    # ── Tag ───────────────────────────────────────────────────────────────────

    def _render_tag_chip(self) -> None:
        tags = self._tag_repo.all_tags()
        self._tag_btn = self._chip_button("Tag", "label")
        with self._tag_btn, ui.menu(), ui.column().classes("p-2 w-48 max-h-64 overflow-y-auto"):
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
        self._set_active(self._tag_btn, bool(self._filters.tags))
        self._emit()

    def _clear_tags(self) -> None:
        self._filters.tags.clear()
        self._set_active(self._tag_btn, False)
        self._emit()

    # ── Camera ────────────────────────────────────────────────────────────────

    def _render_camera_chip(self) -> None:
        cameras = self._unique_cameras()
        self._camera_btn = self._chip_button("Camera", "camera_alt")
        with self._camera_btn, ui.menu(), ui.column().classes("p-2 w-56"):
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
        self._set_active(self._camera_btn, camera is not None)
        self._emit()

    # ── Favorites ─────────────────────────────────────────────────────────────

    def _toggle_favorites(self, e: object) -> None:
        active = getattr(e, "value", False)
        self._filters.favorite_only = active
        if active:
            self._fav_chip.classes(add="on favorite")
        else:
            self._fav_chip.classes(remove="on favorite")
        self._emit()

    # ── Emit ──────────────────────────────────────────────────────────────────

    def _emit(self) -> None:
        self._on_change(self._filters)
