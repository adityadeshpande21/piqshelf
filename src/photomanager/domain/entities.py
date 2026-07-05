from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from photomanager.domain.enums import PhotoStatus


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
    thumb_path: str | None = None
    favorite: bool = False
    indexed_at: datetime | None = None
    embedding: bytes | None = None


@dataclass
class Tag:
    id: int
    name: str
    name_lower: str


@dataclass
class Album:
    id: int
    name: str
    created_at: datetime


@dataclass
class ExifData:
    taken_at: datetime | None = None
    latitude: float | None = None
    longitude: float | None = None
    camera: str | None = None
    width: int | None = None
    height: int | None = None
