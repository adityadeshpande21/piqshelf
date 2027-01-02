from __future__ import annotations

import os
import re
import shutil
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from PIL import Image

from photomanager.config.settings import Settings
from photomanager.data.share_repository import ShareRepository
from photomanager.domain.entities import Photo
from photomanager.system import mac_share
from photomanager.system.images import open_upright

MacShareError = mac_share.MacShareError

PHONE, FULL = "phone", "full"
_LONG_SIDE = {PHONE: 2560, FULL: None}
_KEEP_FOR = 2 * 24 * 3600  # prepared copies are cleared after two days


@dataclass
class Prepared:
    folder: Path
    files: list[Path] = field(default_factory=list)
    photo_ids: list[int] = field(default_factory=list)
    failed: int = 0


def _clean(name: str, fallback: str) -> str:
    """Safe as a file name on any computer, Marathi included."""
    name = re.sub(r'[\x00-\x1f/\\:*?"<>|]+', " ", name)
    return " ".join(name.split()).strip(". ")[:80] or fallback


def _save_copy(photo: Photo, target: Path, size: str) -> None:
    """An upright JPEG that says when the photo was taken and nothing else: no location, no
    camera serial number, no names of people."""
    longest = _LONG_SIDE[size]
    image = open_upright(photo.path, at_least=longest)
    if longest:
        image.thumbnail((longest, longest), Image.Resampling.LANCZOS)
    exif = Image.Exif()
    if photo.taken_at is not None:
        taken = photo.taken_at.strftime("%Y:%m:%d %H:%M:%S")
        exif[306] = taken
        exif.get_ifd(0x8769)[36867] = taken
    image.info = {}
    part = target.with_suffix(".part")
    image.save(part, "JPEG", quality=92, optimize=True, exif=exif)
    if photo.taken_at is not None:
        # Stored without a time zone, so read it as this Mac's own time.
        when = photo.taken_at.replace(tzinfo=None).timestamp()
        os.utime(part, (when, when))
    part.replace(target)


def prepare(
    photos: list[Photo],
    folder: Path,
    size: str = PHONE,
    on_progress: Callable[[int, int], None] = lambda *_: None,
) -> Prepared:
    """Makes the copies to send. Originals are only read, and nothing that is already in the
    folder is replaced."""
    folder.mkdir(parents=True, exist_ok=True)
    out = Prepared(folder)
    used = {p.name.casefold() for p in folder.iterdir()}
    jobs: list[tuple[Photo, Path]] = []
    for photo in photos:
        stem, n = _clean(photo.path.stem, "photo"), 1
        name = f"{stem}.jpg"
        while name.casefold() in used:
            n += 1
            name = f"{stem} {n}.jpg"
        used.add(name.casefold())
        jobs.append((photo, folder / name))

    def work(job: tuple[Photo, Path]) -> bool:
        try:
            _save_copy(job[0], job[1], size)
            return True
        except Exception:
            job[1].with_suffix(".part").unlink(missing_ok=True)
            return False

    with ThreadPoolExecutor(max(1, min(4, (os.cpu_count() or 2) - 1))) as pool:
        for i, (job, ok) in enumerate(zip(jobs, pool.map(work, jobs), strict=True)):
            if ok:
                out.files.append(job[1])
                out.photo_ids.append(job[0].id)
            else:
                out.failed += 1
            on_progress(i + 1, len(jobs))
    return out


def outbox(settings: Settings, name: str) -> Path:
    """A fresh folder for copies that are only needed while sending. It is on the Mac, not on
    the photo drive, and old ones are cleared."""
    base = settings.outbox_dir
    if base.is_dir():
        for old in base.iterdir():
            if old.is_dir() and time.time() - old.stat().st_mtime > _KEEP_FOR:
                shutil.rmtree(old, ignore_errors=True)
    return _unused(base / _clean(f"{name} {datetime.now():%Y-%m-%d %H.%M}", "Photos"))


def folder_for(chosen: Path, name: str) -> Path:
    """Where "Save to a folder" puts the copies: a new folder inside the chosen one."""
    return _unused(chosen / _clean(name, "Photos"))


def _unused(folder: Path) -> Path:
    found, n = folder, 1
    while found.exists():
        n += 1
        found = folder.with_name(f"{folder.name} {n}")
    return found


def hand_over(action: str, prepared: Prepared) -> bool:
    """action: copy, airdrop, messages or mail. False if the user closed the window."""
    return mac_share.run_helper(action, prepared.files)


def show_folder(folder: Path) -> None:
    mac_share.open_folder(folder)


def mark_sent(person_id: int, photo_ids: list[int], shares: ShareRepository) -> None:
    shares.mark(person_id, photo_ids)


def reveal(path: Path) -> bool:
    """Shows a file or folder in the Finder. False if it isn't there."""
    if not path.exists():
        return False
    mac_share.reveal_in_finder(path)
    return True
