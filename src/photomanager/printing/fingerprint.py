from __future__ import annotations

import hashlib

from photomanager.domain.entities import Placement, PrintAlbum, PrintPage

# Bump when the renderer itself changes what a page looks like, so that PDFs made by
# an older version are rendered again. 2: photos are turned the right way up.
RENDERER_VERSION = 2


def compute(
    print_album: PrintAlbum,
    pages: list[PrintPage],
    placements_by_page: dict[int, list[Placement]],
) -> str:
    """Deterministic hash over everything a render depends on. Comparing this
    against print_album.render_fingerprint decides whether a re-render is
    needed at all (US-9.1's "unchanged since last render" skip path)."""
    parts: list[str] = [
        f"renderer:{RENDERER_VERSION}",
        print_album.paper_size,
        "1" if print_album.cut_guides else "0",
        str(print_album.border_width_mm),
        print_album.border_color,
    ]
    for page in sorted(pages, key=lambda p: p.position):
        parts.append(f"page:{page.template_id}")
        placements = sorted(placements_by_page.get(page.id, []), key=lambda p: p.slot_index)
        for placement in placements:
            parts.append(
                f"{placement.slot_index}:{placement.photo_id}:{placement.fit_mode.value}:"
                f"{placement.rotation}:{placement.pan_x}:{placement.pan_y}:{placement.zoom}"
            )
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()
