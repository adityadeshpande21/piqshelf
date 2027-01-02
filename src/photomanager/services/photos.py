from __future__ import annotations

from pathlib import Path

from photomanager.config.constants import RAW_EXTENSIONS
from photomanager.data.album_repository import AlbumRepository
from photomanager.data.photo_repository import PhotoRepository
from photomanager.domain.entities import Album, Photo


def toggle_favorite(photo_id: int, repo: PhotoRepository) -> bool:
    """Returns whether it is a favorite now."""
    photo = repo.get(photo_id)
    if photo is None:
        return False
    repo.set_favorite(photo_id, not photo.favorite)
    return not photo.favorite


def set_favorite_many(photo_ids: list[int], favorite: bool, repo: PhotoRepository) -> None:
    for photo_id in photo_ids:
        repo.set_favorite(photo_id, favorite)


def list_albums(album_repo: AlbumRepository) -> list[tuple[Album, int]]:
    return album_repo.list_all()


def add_to_album(album_id: int, photo_ids: list[int], album_repo: AlbumRepository) -> None:
    for photo_id in photo_ids:
        album_repo.add_photo(album_id, photo_id)


def remove_from_album(album_id: int, photo_ids: list[int], album_repo: AlbumRepository) -> None:
    for photo_id in photo_ids:
        album_repo.remove_photo(album_id, photo_id)


def raw_files_of(photo: Photo, repo: PhotoRepository) -> list[Path]:
    """The RAW files the camera saved along with this JPEG."""
    if photo.path.suffix.lower() in RAW_EXTENSIONS:
        return []
    return [path for path, _ in repo.copies_of(photo.id) if path.suffix.lower() in RAW_EXTENSIONS]


def duplicate_report(repo: PhotoRepository) -> list[list[Photo]]:
    return repo.duplicates()
