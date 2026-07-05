from __future__ import annotations

from collections.abc import Callable
from typing import Any

from nicegui import ui

from photomanager.domain.entities import Tag


class TagEditor:
    """Inline tag editor for a single photo. Renders existing tags as removable chips
    and an autocomplete input for adding new ones."""

    def __init__(
        self,
        photo_id: int,
        tags: list[Tag],
        tag_repo: Any,
        on_change: Callable[[], None] | None = None,
    ) -> None:
        self._photo_id = photo_id
        self._tags = list(tags)
        self._tag_repo = tag_repo
        self._on_change = on_change
        self._all_tag_names = [t.name for t, _ in tag_repo.all_tags()]
        self._render()

    def _render(self) -> None:
        self._container = ui.column().classes("gap-2 w-full")
        with self._container:
            self._chips_row = ui.row().classes("flex-wrap gap-1")
            self._rebuild_chips()
            with ui.row().classes("items-center gap-2"):
                self._input = ui.input(
                    placeholder="Add tag…",
                    autocomplete=self._all_tag_names,
                ).classes("flex-1")
                ui.button(icon="add", on_click=self._add_tag).props("flat dense")

    def _rebuild_chips(self) -> None:
        self._chips_row.clear()
        with self._chips_row:
            for tag in self._tags:
                t = tag  # capture
                ui.chip(
                    t.name,
                    removable=True,
                    on_value_change=lambda e, tag=t: self._remove_tag(tag) if not e.value else None,
                ).props("outline color=indigo")

    def _add_tag(self) -> None:
        name = self._input.value.strip()
        if not name:
            return
        from photomanager.domain.enums import TagSource
        tag = self._tag_repo.get_or_create(name)
        self._tag_repo.add(self._photo_id, tag.id, TagSource.MANUAL)
        if tag not in self._tags:
            self._tags.append(tag)
        self._input.value = ""
        self._rebuild_chips()
        if self._on_change:
            self._on_change()

    def _remove_tag(self, tag: Tag) -> None:
        src = self._tag_repo.source_for(self._photo_id, tag.id)
        self._tag_repo.remove(self._photo_id, tag.id)
        from photomanager.domain.enums import TagSource
        if src == TagSource.AUTO:
            self._tag_repo.suppress(self._photo_id, tag.id)
        self._tags = [t for t in self._tags if t.id != tag.id]
        self._rebuild_chips()
        if self._on_change:
            self._on_change()
