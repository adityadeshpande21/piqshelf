from __future__ import annotations

from collections.abc import Callable

from nicegui.element import Element
from nicegui.events import GenericEventArguments

from photomanager.services.views import View
from photomanager.ui import media


class PhotoWall(Element, component="../web/photo_wall.js"):
    """All photos of a view. `everything_chosen` starts with every photo selected."""

    def __init__(
        self,
        view: View,
        row_height: int,
        on_open: Callable[[int, int], None],
        on_pick: Callable[[list[int]], None] | None = None,
        everything_chosen: bool = False,
    ) -> None:
        super().__init__()
        self.view = view
        self.picked: list[int] = []
        self._props.update(
            base=media.BASE, rowHeight=row_height, selectable=on_pick is not None, all=everything_chosen
        )
        self._set(view)

        def opened(e: GenericEventArguments) -> None:
            on_open(int(e.args["index"]), int(e.args["id"]))

        def picked(e: GenericEventArguments) -> None:
            self.picked = [int(i) for i in e.args["ids"]]
            if on_pick is not None:
                on_pick(self.picked)

        self.on("open", opened)
        self.on("pick", picked)

    def _set(self, view: View) -> None:
        self.view = view
        self._props["view"] = view.key
        self._props["sections"] = [[s.key, s.label, s.count] for s in view.sections]

    def show(self, view: View) -> None:
        self._set(view)
        self.update()

    def resize(self, row_height: int) -> None:
        self._props["rowHeight"] = row_height
        self.update()

    def clear_choice(self) -> None:
        self.run_method("clear")

    def choose_all(self) -> None:
        self.run_method("selectAll")

    def set_favorite(self, photo_id: int, favorite: bool) -> None:
        self.run_method("mark", photo_id, favorite)


class PhotoViewer(Element, component="../web/photo_viewer.js"):
    """One photo over the whole window. What is put inside it shows beside the photo."""

    def __init__(
        self,
        view: View,
        index: int,
        on_show: Callable[[int], None],
        on_close: Callable[[], None],
        on_favorite: Callable[[], None],
    ) -> None:
        super().__init__()
        self._props.update(base=media.BASE, view=view.key, index=index, total=view.total)
        self.on("show", lambda e: on_show(int(e.args["id"])))
        self.on("close", lambda: on_close())
        self.on("favorite", lambda: on_favorite())
