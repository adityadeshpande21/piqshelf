from __future__ import annotations

import threading
import time
from pathlib import Path

from photomanager.ai.protocols import EmbedderProvider
from photomanager.config.constants import EMBED_CURSOR_KEY
from photomanager.data.photo_repository import PhotoRepository
from photomanager.domain.jobs import JobProgress
from photomanager.search.query_builder import here


def run_embedding_pass(
    repo: PhotoRepository,
    embedder: EmbedderProvider,
    progress: JobProgress,
    pause_event: threading.Event,
) -> None:
    """Embed all indexed photos lacking an embedding. Idempotent/resumable: the
    `embedding IS NULL` predicate naturally excludes already-embedded rows on
    every run, so a killed-and-restarted pass just re-queries and continues --
    no path-cursor seek logic needed (unlike scan, which must resume mid-walk).
    """
    rows = repo._conn.execute(
        f"SELECT id, path FROM photo WHERE {here()} AND embedding IS NULL ORDER BY id"
    ).fetchall()
    progress.total = len(rows)
    start_time = time.monotonic()

    for i, row in enumerate(rows):
        pause_event.wait()
        photo_id, path = row["id"], row["path"]
        progress.current_file = path

        try:
            vec_bytes = embedder.embed_image(Path(path))
            repo._conn.execute(
                "UPDATE photo SET embedding = ? WHERE id = ?", (vec_bytes, photo_id)
            )
            repo._conn.commit()
        except Exception:
            progress.error_count += 1

        progress.done = i + 1
        repo.set_app_state(EMBED_CURSOR_KEY, str(photo_id))

        elapsed = time.monotonic() - start_time
        if progress.done > 0 and progress.total:
            progress.eta_seconds = elapsed / progress.done * (progress.total - progress.done)

    if progress.total and progress.done == progress.total:
        repo.set_app_state(EMBED_CURSOR_KEY, "")
