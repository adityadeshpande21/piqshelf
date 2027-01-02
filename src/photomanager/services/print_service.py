from __future__ import annotations

import shutil
import threading
from enum import StrEnum
from pathlib import Path

from photomanager.config.settings import Settings
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.print_repository import PrintAlbumRepository
from photomanager.domain.entities import Placement, PrintAlbum, PrintPage
from photomanager.domain.enums import FitMode, JobKind
from photomanager.domain.jobs import JobProgress
from photomanager.printing import fingerprint as fingerprint_mod
from photomanager.printing import reslot as reslot_mod
from photomanager.printing import templates
from photomanager.printing.renderer import render_print_album
from photomanager.system.job_runner import JobRunner


def paper_sizes() -> list[str]:
    return list(templates.PAPER_SIZES_MM)


def paper_size_mm(paper_size: str) -> tuple[float, float]:
    return templates.PAPER_SIZES_MM[paper_size]


def templates_for(paper_size: str) -> list[templates.Template]:
    return templates.templates_for(paper_size)


def get_template(template_id: str) -> templates.Template:
    return templates.get_template(template_id)


def create_print_album(
    name: str, source_album_id: int | None, paper_size: str, print_repo: PrintAlbumRepository
) -> PrintAlbum:
    """A-9.1/A-9.2: creates the print album plus one empty page on its first
    (default) template, so the canvas always has a page to land on."""
    print_album = print_repo.create(name, source_album_id, paper_size)
    default_template = templates.templates_for(paper_size)[0]
    print_repo.add_page(print_album.id, default_template.id)
    return print_album


def add_page(
    print_album_id: int, template_id: str, print_repo: PrintAlbumRepository
) -> PrintPage:
    return print_repo.add_page(print_album_id, template_id)


def place(
    page_id: int, slot_index: int, photo_id: int, print_repo: PrintAlbumRepository
) -> Placement:
    return print_repo.add_placement(page_id, slot_index, photo_id)


def remove(placement_id: int, print_repo: PrintAlbumRepository) -> None:
    print_repo.delete_placement(placement_id)


def swap(placement_a: Placement, placement_b: Placement, print_repo: PrintAlbumRepository) -> None:
    """Exchange the two slots' photos. Transforms reset to defaults on both
    sides -- crops are slot-shape-specific, not photo-specific, so neither
    slot's prior transform is meaningful for the photo now occupying it."""
    print_repo.update_placement(
        placement_a.id, photo_id=placement_b.photo_id,
        fit_mode=FitMode.FILL, rotation=0, pan_x=0.5, pan_y=0.5, zoom=1.0,
    )
    print_repo.update_placement(
        placement_b.id, photo_id=placement_a.photo_id,
        fit_mode=FitMode.FILL, rotation=0, pan_x=0.5, pan_y=0.5, zoom=1.0,
    )


def move(
    page_id: int, placement_id: int, to_slot_index: int, photo_id: int,
    print_repo: PrintAlbumRepository,
) -> None:
    """Relocates a filled slot's photo onto an empty slot. Caller guarantees
    to_slot_index is currently empty."""
    print_repo.delete_placement(placement_id)
    print_repo.add_placement(page_id, to_slot_index, photo_id)


def change_page_layout(
    page_id: int, new_template_id: str, print_repo: PrintAlbumRepository
) -> reslot_mod.ReslotResult:
    """US-8.8: re-slot existing placements onto the new template in reading
    order; whatever doesn't fit is dropped."""
    old_placements = print_repo.placements_for(page_id)  # already slot_index-ascending
    new_template = templates.get_template(new_template_id)
    result = reslot_mod.reslot_for_new_template(old_placements, new_template)

    print_repo.set_page_template(page_id, new_template_id)
    for kept in result.kept:  # must persist in this (ascending target) order
        print_repo.update_placement(kept.id, slot_index=kept.slot_index)
    for placement_id in result.dropped_ids:
        print_repo.delete_placement(placement_id)

    return result


def duplicate_page(page_id: int, print_repo: PrintAlbumRepository) -> PrintPage:
    """Copies a page (same template, same placements including crop
    transforms) and inserts the copy immediately after the source."""
    page = print_repo.get_page(page_id)
    assert page is not None
    new_page = print_repo.add_page(page.print_album_id, page.template_id)
    for placement in print_repo.placements_for(page_id):
        added = print_repo.add_placement(new_page.id, placement.slot_index, placement.photo_id)
        print_repo.update_placement(
            added.id, fit_mode=placement.fit_mode, rotation=placement.rotation,
            pan_x=placement.pan_x, pan_y=placement.pan_y, zoom=placement.zoom,
        )

    pages = print_repo.pages_for(page.print_album_id)
    ordered_ids = [p.id for p in pages if p.id != new_page.id]
    ordered_ids.insert(ordered_ids.index(page_id) + 1, new_page.id)
    print_repo.reorder_pages(page.print_album_id, ordered_ids)

    reloaded = print_repo.get_page(new_page.id)
    assert reloaded is not None
    return reloaded


def delete_page(page_id: int, print_repo: PrintAlbumRepository) -> None:
    print_repo.delete_page(page_id)


def move_page(
    print_album_id: int, page_id: int, direction: int, print_repo: PrintAlbumRepository
) -> None:
    """direction: -1 (up) or +1 (down). No-op at either end."""
    ids = [p.id for p in print_repo.pages_for(print_album_id)]
    i = ids.index(page_id)
    j = i + direction
    if 0 <= j < len(ids):
        ids[i], ids[j] = ids[j], ids[i]
        print_repo.reorder_pages(print_album_id, ids)


def set_border(
    print_album_id: int, border_width_mm: float, border_color: str, print_repo: PrintAlbumRepository
) -> None:
    """Adjustable spacing shown around and between every photo in the print
    album, plus its color -- a per-print-album setting."""
    print_repo.set_border(print_album_id, border_width_mm, border_color)


def delete_print_album(print_album_id: int, print_repo: PrintAlbumRepository, settings: Settings) -> None:
    print_repo.delete(print_album_id)
    pdf_path = settings.prints_dir / f"{print_album_id}.pdf"
    if pdf_path.exists():
        pdf_path.unlink()


class RenderStartResult(StrEnum):
    STARTED = "started"
    ALREADY_RUNNING = "already_running"
    PHOTOS_AWAY = "photos_away"


def render(
    print_album_id: int,
    print_repo: PrintAlbumRepository,
    photo_repo: PhotoRepository,
    settings: Settings,
    runner: JobRunner,
) -> RenderStartResult:
    """Renders every page of a print album into one exact-size PDF as a
    background job (same JobRunner/progress-banner path as scan/sync/embed)."""
    if runner.is_running():
        return RenderStartResult.ALREADY_RUNNING

    print_album = print_repo.get(print_album_id)
    assert print_album is not None
    pages = print_repo.pages_for(print_album_id)
    placements_by_page = {page.id: print_repo.placements_for(page.id) for page in pages}
    photo_ids = {p.photo_id for placements in placements_by_page.values() for p in placements}
    photos_by_id = {pid: photo for pid in photo_ids if (photo := photo_repo.get(pid)) is not None}
    if any(photo_repo.is_away(photo.source_id) for photo in photos_by_id.values()):
        return RenderStartResult.PHOTOS_AWAY  # those slots would print empty
    settings.prints_dir.mkdir(parents=True, exist_ok=True)
    out_path = settings.prints_dir / f"{print_album_id}.pdf"

    def _render_job(progress: JobProgress, pause_event: threading.Event) -> None:
        render_print_album(
            print_album, pages, placements_by_page, photos_by_id, out_path, progress, pause_event
        )
        digest = fingerprint_mod.compute(print_album, pages, placements_by_page)
        print_repo.set_render_fingerprint(print_album_id, digest)

    runner.submit(_render_job, JobKind.RENDER)
    return RenderStartResult.STARTED


def save_pdf(print_album_id: int, dest_path: Path, settings: Settings) -> bool:
    """Copies the last-rendered PDF to dest_path. Returns False if no render
    has completed yet (US-9.4's guaranteed path only applies once one has)."""
    src = settings.prints_dir / f"{print_album_id}.pdf"
    if not src.exists():
        return False
    shutil.copy(src, dest_path)
    return True
