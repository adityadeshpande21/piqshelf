from __future__ import annotations

import io
import threading
from dataclasses import replace
from pathlib import Path

from PIL import Image
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas as pdf_canvas

from photomanager.domain.entities import Photo, Placement, PrintAlbum, PrintPage
from photomanager.domain.enums import FitMode
from photomanager.domain.jobs import JobProgress
from photomanager.printing.templates import PAPER_SIZES_MM, SlotRect, get_template

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

# Matches the --pm-paper design token (#FDFBF4) -- fit-with-border renders an
# honest paper-colored letterbox rather than a fake/placeholder color.
_PAPER_RGB = (0xFD, 0xFB, 0xF4)

_RENDER_DPI = 300


def _slot_px_size(slot: SlotRect) -> tuple[int, int]:
    px_w = round(slot.w / 25.4 * _RENDER_DPI)
    px_h = round(slot.h / 25.4 * _RENDER_DPI)
    return max(px_w, 1), max(px_h, 1)


def _hex_to_rgb01(hex_color: str) -> tuple[float, float, float]:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return r / 255, g / 255, b / 255


def _inset_slot(slot: SlotRect, border_mm: float) -> SlotRect:
    """Shrinks a slot's rectangle by border_mm on every side -- the space this
    opens up shows the page's border-colored background underneath, both
    between adjacent photos and around the page edge."""
    if border_mm <= 0:
        return slot
    return replace(
        slot,
        x=slot.x + border_mm,
        y=slot.y + border_mm,
        w=max(slot.w - 2 * border_mm, 0.1),
        h=max(slot.h - 2 * border_mm, 0.1),
    )


def _compose_slot_image(photo_path: Path, placement: Placement, slot: SlotRect) -> Image.Image:
    px_w, px_h = _slot_px_size(slot)

    with Image.open(photo_path) as raw:
        img = raw.convert("RGB")

    if placement.rotation:
        img = img.rotate(-placement.rotation, expand=True)

    img_w, img_h = img.size

    if placement.fit_mode == FitMode.FIT:
        scale = min(px_w / img_w, px_h / img_h)
        new_w, new_h = max(round(img_w * scale), 1), max(round(img_h * scale), 1)
        resized_photo = img.resize((new_w, new_h), Image.LANCZOS)
        canvas_img = Image.new("RGB", (px_w, px_h), _PAPER_RGB)
        offset = ((px_w - new_w) // 2, (px_h - new_h) // 2)
        canvas_img.paste(resized_photo, offset)
        return canvas_img

    # fill: crop to the slot's aspect ratio, centered at (pan_x, pan_y), scaled by zoom
    slot_aspect = px_w / px_h
    if img_w / img_h > slot_aspect:
        crop_h = float(img_h)
        crop_w = crop_h * slot_aspect
    else:
        crop_w = float(img_w)
        crop_h = crop_w / slot_aspect

    zoom = max(placement.zoom, 1.0)
    crop_w /= zoom
    crop_h /= zoom

    cx = placement.pan_x * img_w
    cy = placement.pan_y * img_h
    x0 = min(max(cx - crop_w / 2, 0), img_w - crop_w)
    y0 = min(max(cy - crop_h / 2, 0), img_h - crop_h)
    cropped = img.crop((x0, y0, x0 + crop_w, y0 + crop_h))
    return cropped.resize((px_w, px_h), Image.LANCZOS)


def render_print_album(
    print_album: PrintAlbum,
    pages: list[PrintPage],
    placements_by_page: dict[int, list[Placement]],
    photos_by_id: dict[int, Photo],
    out_path: Path,
    progress: JobProgress,
    pause_event: threading.Event,
) -> None:
    """Compose every page of a print album into one exact-physical-size,
    multi-page PDF, one page at a time (bounded memory: ~one composed page +
    one decoding photo, never the whole album)."""
    ordered_pages = sorted(pages, key=lambda p: p.position)
    progress.total = len(ordered_pages)
    progress.done = 0

    if not ordered_pages:
        return

    paper_w_mm, paper_h_mm = PAPER_SIZES_MM[print_album.paper_size]
    page_w_pt, page_h_pt = paper_w_mm * mm, paper_h_mm * mm

    border_mm = print_album.border_width_mm
    border_rgb01 = _hex_to_rgb01(print_album.border_color) if border_mm > 0 else None

    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        c = pdf_canvas.Canvas(str(out_path), pagesize=(page_w_pt, page_h_pt))
        for i, page in enumerate(ordered_pages):
            pause_event.wait()
            progress.current_file = f"Page {i + 1} of {len(ordered_pages)}"

            if border_rgb01 is not None:
                c.setFillColorRGB(*border_rgb01)
                c.rect(0, 0, page_w_pt, page_h_pt, fill=1, stroke=0)

            template = get_template(page.template_id)
            placements = {p.slot_index: p for p in placements_by_page.get(page.id, [])}

            for slot_index, slot in enumerate(template.slots):
                placement = placements.get(slot_index)
                if placement is None:
                    continue
                photo = photos_by_id.get(placement.photo_id)
                if photo is None or not photo.path.exists():
                    continue

                inset = _inset_slot(slot, border_mm)
                composed = _compose_slot_image(photo.path, placement, inset)
                buf = io.BytesIO()
                composed.save(buf, format="JPEG", quality=92)
                buf.seek(0)

                x_pt = inset.x * mm
                y_pt = page_h_pt - (inset.y + inset.h) * mm
                c.drawImage(
                    ImageReader(buf), x_pt, y_pt, width=inset.w * mm, height=inset.h * mm
                )

            c.showPage()
            progress.done = i + 1

        c.save()
    except OSError:
        if out_path.exists():
            out_path.unlink()
        raise
