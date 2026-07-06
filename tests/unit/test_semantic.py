from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from photomanager.data.connection import get_write_connection
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.schema import ensure_schema
from photomanager.domain.entities import Photo
from photomanager.domain.enums import PhotoStatus
from photomanager.search.semantic import SemanticSearcher


class FakeEmbedder:
    """Stub EmbedderProvider whose embed_text always returns a fixed, known vector."""

    def __init__(self, text_vector: np.ndarray) -> None:
        self._text_vector = text_vector

    def embed_image(self, image_path: Path) -> bytes:
        raise NotImplementedError

    def embed_text(self, query: str) -> bytes:
        return self._text_vector.astype(np.float32).tobytes()


def make_repo(tmp_path: Path) -> PhotoRepository:
    conn = get_write_connection(tmp_path / "test.db")
    ensure_schema(conn)
    return PhotoRepository(conn)


def insert_photo_with_embedding(repo: PhotoRepository, content_hash: str, vector: np.ndarray) -> int:
    photo_id = repo.upsert(
        Photo(
            id=0,
            content_hash=content_hash,
            path=Path(f"/tmp/{content_hash}.jpg"),
            filename=f"{content_hash}.jpg",
            mtime=1700000000,
            filesize=1024,
            status=PhotoStatus.INDEXED,
            taken_at=datetime(2023, 1, 1, tzinfo=UTC),
        )
    )
    repo._conn.execute(
        "UPDATE photo SET embedding = ? WHERE id = ?",
        (vector.astype(np.float32).tobytes(), photo_id),
    )
    repo._conn.commit()
    return photo_id


def test_search_ranks_by_cosine_similarity(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)

    # Unambiguous ranking: A is an exact match, C is close, B is orthogonal.
    id_a = insert_photo_with_embedding(repo, "a", np.array([1.0, 0.0, 0.0, 0.0]))
    id_b = insert_photo_with_embedding(repo, "b", np.array([0.0, 1.0, 0.0, 0.0]))
    id_c = insert_photo_with_embedding(repo, "c", np.array([0.9, 0.1, 0.0, 0.0]))

    searcher = SemanticSearcher(repo)
    embedder = FakeEmbedder(np.array([1.0, 0.0, 0.0, 0.0]))

    result = searcher.search("anything", embedder, top_k=10)

    assert result == [id_a, id_c, id_b]


def test_search_respects_top_k(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    for i in range(5):
        insert_photo_with_embedding(repo, f"h{i}", np.array([float(i), 0.0]))

    searcher = SemanticSearcher(repo)
    embedder = FakeEmbedder(np.array([1.0, 0.0]))

    result = searcher.search("anything", embedder, top_k=2)

    assert len(result) == 2


def test_search_with_no_embeddings_returns_empty(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    searcher = SemanticSearcher(repo)
    embedder = FakeEmbedder(np.array([1.0, 0.0]))

    assert searcher.search("anything", embedder) == []
