from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

# Paper physical dimensions in millimeters (portrait). Only A4 ships in v1;
# adding a size later is new template assets + one entry here, nothing else.
PAPER_SIZES_MM: dict[str, tuple[float, float]] = {
    "A4": (210.0, 297.0),
}

_ASSETS_DIR = Path(__file__).parent / "assets"


@dataclass(frozen=True)
class SlotRect:
    """A slot's rectangle in millimeters, measured from the sheet's top-left corner."""

    x: float
    y: float
    w: float
    h: float


@dataclass(frozen=True)
class Template:
    id: str
    paper_size: str
    label: str
    slots: list[SlotRect]


def _load_registry() -> dict[str, Template]:
    """Loads every JSON asset in assets/ into the registry.

    Convention (not mechanically enforced): each asset's "slots" list must be
    authored in reading order (top-left to bottom-right) -- printing.reslot
    relies on old slot_index already encoding reading position when a page's
    template changes.
    """
    registry: dict[str, Template] = {}
    for path in sorted(_ASSETS_DIR.glob("*.json")):
        data = json.loads(path.read_text())
        template_id = data["id"]
        if template_id in registry:
            raise ValueError(f"Duplicate template_id in assets: {template_id}")

        paper_size = data["paper_size"]
        if paper_size not in PAPER_SIZES_MM:
            raise ValueError(f"Template {template_id} references unknown paper_size {paper_size}")
        paper_w, paper_h = PAPER_SIZES_MM[paper_size]

        slots = [SlotRect(x=s["x"], y=s["y"], w=s["w"], h=s["h"]) for s in data["slots"]]
        for i, slot in enumerate(slots):
            if slot.x < 0 or slot.y < 0 or slot.x + slot.w > paper_w or slot.y + slot.h > paper_h:
                raise ValueError(
                    f"Template {template_id} slot {i} exceeds {paper_size} paper bounds"
                )

        registry[template_id] = Template(
            id=template_id, paper_size=paper_size, label=data["label"], slots=slots
        )
    return registry


_REGISTRY = _load_registry()


def templates_for(paper_size: str) -> list[Template]:
    return [t for t in _REGISTRY.values() if t.paper_size == paper_size]


def get_template(template_id: str) -> Template:
    try:
        return _REGISTRY[template_id]
    except KeyError:
        raise ValueError(f"Unknown template_id: {template_id}") from None
