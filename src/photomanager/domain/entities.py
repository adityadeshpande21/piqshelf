from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from photomanager.domain.enums import FitMode, PhotoStatus


@dataclass
class Source:
    """A folder of photos, on the Mac or on any drive."""

    id: int
    path: Path
    label: str
    volume_id: str | None = None  # the drive's own id, which survives renaming it
    inside: str | None = None  # where the folder is on that drive
    connected: bool = True
    unfinished: bool = False  # a scan is due or was cut short
    thumbs_on_mac: bool = False  # the drive can't be written to
    color: int = 0  # which of the eight pastels marks it
    auto_check: bool = True  # look for new photos at launch and when its drive is connected


@dataclass(frozen=True)
class Folder:
    """A folder inside a source. `rel` ends with a slash; '' is the source itself."""

    source_id: int
    rel: str
    photos: int = 0  # here and in every folder below
    has_folders: bool = False

    @property
    def name(self) -> str:
        return self.rel.rstrip("/").rsplit("/", 1)[-1]


@dataclass(frozen=True)
class ScanRun:
    source_id: int
    rel: str
    started_at: datetime
    finished_at: datetime | None
    state: str
    added: int
    changed: int
    missing: int
    failed: int


@dataclass(frozen=True)
class ScanProblem:
    path: Path
    source_id: int | None
    reason: str


@dataclass
class Photo:
    id: int
    content_hash: str
    path: Path
    filename: str
    mtime: int
    filesize: int
    status: PhotoStatus
    taken_at: datetime | None = None
    latitude: float | None = None
    longitude: float | None = None
    place: str | None = None
    camera: str | None = None
    width: int | None = None
    height: int | None = None
    meta_version: int = 0
    thumb_path: str | None = None
    favorite: bool = False
    source_id: int | None = None
    indexed_at: datetime | None = None


@dataclass
class Tag:
    id: int
    name: str
    name_lower: str
    other_name: str | None = None  # in Marathi
    grouping: str | None = None  # None: made by the user
    phrases: tuple[str, ...] = ()  # how the tag is described to the picture model
    looked_for: bool = False  # PiqShelf adds it by itself
    cutoff: float | None = None  # None: the usual certainty
    level: str | None = None  # the user wants "fewer" or "more" photos than usual


@dataclass
class Album:
    id: int
    name: str
    created_at: datetime


@dataclass
class PrintAlbum:
    id: int
    name: str
    source_album_id: int | None
    paper_size: str
    cut_guides: bool
    created_at: datetime
    updated_at: datetime
    border_width_mm: float = 0.0
    border_color: str = "#FFFFFF"
    render_fingerprint: str | None = None
    last_viewed_page: int | None = None


@dataclass
class PrintPage:
    id: int
    print_album_id: int
    position: int
    template_id: str


@dataclass
class Placement:
    id: int
    page_id: int
    slot_index: int
    photo_id: int
    fit_mode: FitMode = FitMode.FILL
    rotation: int = 0
    pan_x: float = 0.5
    pan_y: float = 0.5
    zoom: float = 1.0


@dataclass
class ExifData:
    orientation: int = 1
    taken_at: datetime | None = None
    latitude: float | None = None
    longitude: float | None = None
    camera: str | None = None
    width: int | None = None
    height: int | None = None
