from __future__ import annotations

from dataclasses import replace

from photomanager.ai.protocols import EmbedderProvider
from photomanager.data.album_repository import AlbumRepository
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.tag_repository import TagRepository
from photomanager.domain.entities import Album, Photo
from photomanager.domain.enums import TagSource
from photomanager.search.filters import FilterSet, Page
from photomanager.search.semantic import SemanticSearcher


def search_photos(
    filters: FilterSet,
    page: Page,
    repo: PhotoRepository,
    searcher: SemanticSearcher | None = None,
    embedder: EmbedderProvider | None = None,
) -> tuple[list[Photo], int]:
    if filters.semantic_query and searcher is not None and embedder is not None:
        candidate_ids = searcher.search(filters.semantic_query, embedder, top_k=500)
        ranked_filters = replace(filters, candidate_ids=candidate_ids)
        photos = repo.query(ranked_filters, page)
        count = repo.count(ranked_filters)
        rank = {photo_id: i for i, photo_id in enumerate(candidate_ids)}
        photos.sort(key=lambda p: rank.get(p.id, len(candidate_ids)))
        return photos, count
    return repo.query(filters, page), repo.count(filters)


def photo_detail(photo_id: int, repo: PhotoRepository) -> Photo | None:
    return repo.get(photo_id)


def toggle_favorite(photo_id: int, repo: PhotoRepository) -> None:
    photo = repo.get(photo_id)
    if photo is not None:
        repo.set_favorite(photo_id, not photo.favorite)


def set_favorite_many(photo_ids: list[int], favorite: bool, repo: PhotoRepository) -> None:
    for photo_id in photo_ids:
        repo.set_favorite(photo_id, favorite)


def apply_tags(
    photo_ids: list[int],
    add: list[str],
    remove: list[str],
    repo: PhotoRepository,
    tag_repo: TagRepository,
) -> None:
    """Bulk tag edit. Auto-tag removals are suppressed so they don't reappear on re-index."""
    for photo_id in photo_ids:
        for name in add:
            tag = tag_repo.get_or_create(name)
            tag_repo.add(photo_id, tag.id, TagSource.MANUAL)
        for name in remove:
            existing = tag_repo.get_or_create(name)
            src = tag_repo.source_for(photo_id, existing.id)
            tag_repo.remove(photo_id, existing.id)
            if src == TagSource.AUTO:
                tag_repo.suppress(photo_id, existing.id)


def list_albums(album_repo: AlbumRepository) -> list[tuple[Album, int]]:
    return album_repo.list_all()


def album_photos(
    album_id: int, page: Page, album_repo: AlbumRepository
) -> tuple[list[Photo], int]:
    return album_repo.photos_in(album_id, page), album_repo.count_in(album_id)


def create_album(name: str, album_repo: AlbumRepository) -> Album:
    return album_repo.create(name)


def rename_album(album_id: int, name: str, album_repo: AlbumRepository) -> None:
    album_repo.rename(album_id, name)


def delete_album(album_id: int, album_repo: AlbumRepository) -> None:
    album_repo.delete(album_id)


def add_to_album(
    album_id: int, photo_ids: list[int], album_repo: AlbumRepository
) -> None:
    for photo_id in photo_ids:
        album_repo.add_photo(album_id, photo_id)


def remove_from_album(
    album_id: int, photo_id: int, album_repo: AlbumRepository
) -> None:
    album_repo.remove_photo(album_id, photo_id)


def duplicate_report(repo: PhotoRepository) -> list[list[Photo]]:
    return repo.duplicates()


def embedding_status(repo: PhotoRepository) -> tuple[int, int]:
    """(embedded, total) over indexed photos -- drives the semantic-search readiness UI."""
    return repo.embedding_counts()
