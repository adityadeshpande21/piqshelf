from __future__ import annotations

import numpy as np

from photomanager.ai.protocols import EmbedderProvider
from photomanager.data.photo_repository import PhotoRepository


class SemanticSearcher:
    """Loads all non-null embeddings into an in-memory (N, dim) float32 matrix
    for brute-force cosine similarity (AD-8 -- no vector DB; fine up to ~100k
    photos). The vector dimension is inferred from the stored data rather than
    hardcoded, since it depends on whichever embedder produced it.
    """

    def __init__(self, repo: PhotoRepository) -> None:
        rows = repo._conn.execute(
            "SELECT id, embedding FROM photo WHERE embedding IS NOT NULL"
        ).fetchall()
        self._photo_ids: list[int] = [r["id"] for r in rows]
        if rows:
            dim = len(rows[0]["embedding"]) // 4  # float32 = 4 bytes
            self._matrix = np.frombuffer(
                b"".join(r["embedding"] for r in rows), dtype=np.float32
            ).reshape(len(rows), dim)
        else:
            self._matrix = np.zeros((0, 0), dtype=np.float32)

    def search(self, query_text: str, embedder: EmbedderProvider, top_k: int = 100) -> list[int]:
        """Embed the query and rank stored photos by cosine similarity. Embeddings
        are L2-normalized at write time (see ai/mlx_provider.py), so a plain dot
        product is equivalent to cosine similarity -- no re-normalization here."""
        if not self._photo_ids:
            return []
        query_vec = np.frombuffer(embedder.embed_text(query_text), dtype=np.float32)
        scores = self._matrix @ query_vec
        top_idx = np.argsort(-scores)[:top_k]
        return [self._photo_ids[i] for i in top_idx]
