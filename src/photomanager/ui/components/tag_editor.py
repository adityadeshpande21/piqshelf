from __future__ import annotations

from collections.abc import Callable
from typing import Any

from nicegui import ui

from photomanager.domain.entities import Tag
from photomanager.domain.enums import TagSource


class TagEditor:
    """Inline tag editor for a single photo. Renders existing tags as removable chips
    (accent-soft for manual tags, alt-palette for auto-detected tags) and an
    autocomplete input for adding new ones."""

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
                ui.button(icon="add", on_click=self._add_tag).classes(
                    remove="pm-btn", add="pm-btn-sm"
                )

    def _rebuild_chips(self) -> None:
        self._chips_row.clear()
        with self._chips_row:
            for tag in self._tags:
                t = tag  # capture
                source = self._tag_repo.source_for(self._photo_id, t.id)
                tag_class = "pm-tag-sys" if source == TagSource.AUTO else "pm-tag"
                ui.chip(
                    t.name,
                    removable=True,
                    on_value_change=lambda e, tag=t: self._remove_tag(tag) if not e.value else None,
                ).classes(remove="pm-chip", add=tag_class)

    def _add_tag(self) -> None:
        name = self._input.value.strip()
        if not name:
            return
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
        if src == TagSource.AUTO:
            self._tag_repo.suppress(self._photo_id, tag.id)
        self._tags = [t for t in self._tags if t.id != tag.id]
        self._rebuild_chips()
        if self._on_change:
            self._on_change()


class BulkTagEditor:
    """Tag editor for a multi-photo selection (doc 13 §5.9). Tags present on every
    selected photo render as full pm-tag chips; tags present on only some render as
    dashed pm-tag-partial chips labeled "name (k/n)". Edits are staged locally and
    committed as one services.photos.apply_tags(...) call when Apply is pressed."""

    def __init__(
        self,
        photo_ids: list[int],
        tag_repo: Any,
        repo: Any,
        on_apply: Callable[[], None] | None = None,
    ) -> None:
        self._photo_ids = photo_ids
        self._tag_repo = tag_repo
        self._repo = repo
        self._on_apply = on_apply
        self._all_tag_names = [t.name for t, _ in tag_repo.all_tags()]

        self._counts: dict[str, int] = {}
        for photo_id in photo_ids:
            for tag in tag_repo.tags_for(photo_id):
                self._counts[tag.name] = self._counts.get(tag.name, 0) + 1

        self._to_add: set[str] = set()
        self._to_remove: set[str] = set()
        self._render()

    def _render(self) -> None:
        self._container = ui.column().classes("gap-3 w-full")
        with self._container:
            self._chips_row = ui.row().classes("flex-wrap gap-1")
            self._rebuild_chips()
            with ui.row().classes("items-center gap-2"):
                self._input = ui.input(
                    placeholder="Add tag…",
                    autocomplete=self._all_tag_names,
                ).classes("flex-1")
                ui.button(icon="add", on_click=self._stage_add).classes(
                    remove="pm-btn", add="pm-btn-sm"
                )

    def _rebuild_chips(self) -> None:
        n = len(self._photo_ids)
        self._chips_row.clear()
        with self._chips_row:
            names = set(self._counts) | self._to_add
            for name in sorted(names - self._to_remove):
                count = self._counts.get(name, n if name in self._to_add else 0)
                label = name if count == n else f"{name} ({count}/{n})"
                tag_class = "pm-tag" if count == n else "pm-tag-partial"
                ui.chip(
                    label,
                    removable=True,
                    on_value_change=lambda e, name=name: self._stage_remove(name) if not e.value else None,
                ).classes(remove="pm-chip", add=tag_class)

    def _stage_add(self) -> None:
        name = self._input.value.strip()
        if not name:
            return
        self._to_add.add(name)
        self._to_remove.discard(name)
        self._input.value = ""
        self._rebuild_chips()

    def _stage_remove(self, name: str) -> None:
        self._to_add.discard(name)
        self._to_remove.add(name)
        self._rebuild_chips()

    def apply(self) -> None:
        from photomanager.services import photos as photo_svc

        photo_svc.apply_tags(
            self._photo_ids, list(self._to_add), list(self._to_remove), self._repo, self._tag_repo
        )
        if self._on_apply:
            self._on_apply()
