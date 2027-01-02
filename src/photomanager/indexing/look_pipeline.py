"""Works out what photos show, and which of the wanted tags fit them."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import numpy as np
from PIL import Image

from photomanager.ai.protocols import PictureProvider, Vectors
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.tag_repository import TagRepository
from photomanager.data.vector_repository import VectorRepository
from photomanager.domain.entities import Tag
from photomanager.domain.festivals import festival_on, is_known
from photomanager.domain.jobs import JobProgress
from photomanager.domain.tag_catalog import (
    ASK,
    BACKGROUND,
    CATALOG,
    IN_SEASON,
    NO_HELP_BELOW,
    OUT_OF_SEASON,
    SURE,
)
from photomanager.system.images import open_upright

_BATCH, _COMPARE = 32, 10_000


def _open(job: tuple[int, str, str | None]) -> Image.Image | None:
    """The thumbnail is large enough, and far quicker to open than the photo."""
    _, path, thumb = job
    for file in (thumb, path):
        try:
            if file:
                return open_upright(Path(file), at_least=512)
        except OSError:
            continue
        except Exception:
            return None
    return None


def run_look_pass(
    folders: list[Path],
    vectors: VectorRepository,
    model: PictureProvider,
    progress: JobProgress,
    pause_event: threading.Event,
) -> None:
    """Describes every photo that has no description yet. Each batch is saved as it finishes,
    so an interrupted run carries on where it stopped."""
    progress.total, progress.done, progress.eta_seconds = vectors.missing_count(), 0, None
    start_time, last = time.monotonic(), 0
    with ThreadPoolExecutor(4) as pool:
        while batch := vectors.missing(after=last, limit=_BATCH):
            pause_event.wait()
            last = batch[-1][0]
            progress.current_file = Path(batch[0][1]).name
            opened = [(job[0], image) for job, image in zip(batch, pool.map(_open, batch), strict=True) if image]
            if len(opened) < len(batch) and (gone := next((f for f in folders if not f.is_dir()), None)):
                raise FileNotFoundError(f"{gone} was disconnected")
            progress.error_count += len(batch) - len(opened)
            if opened:
                vectors.save([i for i, _ in opened], model.pictures([image for _, image in opened]))
            progress.done += len(batch)
            elapsed = time.monotonic() - start_time
            progress.eta_seconds = elapsed / progress.done * max(0, (progress.total or 0) - progress.done)


def everything_else(model: PictureProvider) -> Vectors:
    """The average direction of many descriptions. Taking it away leaves what sets a photo or a
    tag apart, which is what has to be compared: every photo looks a little like everything."""
    return np.asarray(model.words([*BACKGROUND, *(p for c in CATALOG for p in c.phrases)]).mean(0), np.float32)


def run_tag_pass(
    repo: PhotoRepository,
    model: PictureProvider,
    version: int,
    progress: JobProgress,
    pause_event: threading.Event,
) -> None:
    """Gives photos the tags that surely fit, and keeps the ones that might for the user to
    answer. Only compares numbers, so a whole library takes minutes, not hours."""
    tag_repo, vectors = TagRepository(repo._conn), VectorRepository(repo._conn)
    progress.total, progress.done, progress.eta_seconds = vectors.untagged_count(version), 0, None
    progress.current_file = None
    if not progress.total:
        return
    every = [t for t in tag_repo.every() if t.phrases]
    rules = _Rules([t for t in every if t.looked_for], model)
    refused = tag_repo.suppressed()
    last = 0
    while True:
        pause_event.wait()
        ids, photos = vectors.untagged(version, last, _COMPARE)
        if not len(ids):
            break
        last = int(ids[-1])
        score = rules.score(photos.astype(np.float32), repo.taken_on([int(i) for i in ids]))
        found: tuple[list[tuple[int, int, float]], list[tuple[int, int, float]]] = ([], [])
        for kept, mask in zip(found, (score >= 0, (score < 0) & (score >= -ASK)), strict=True):
            for row, column in zip(*np.nonzero(mask), strict=True):
                pair = (int(ids[row]), rules.tags[column].id)
                if pair not in refused:
                    kept.append((*pair, round(float(score[row, column]), 4)))
        tag_repo.store_found([int(i) for i in ids], [t.id for t in every], *found, version)
        progress.done += len(ids)
    tag_repo.forget_answered()


class _Rules:
    def __init__(self, tags: list[Tag], model: PictureProvider) -> None:
        self.tags = tags
        known = {c.name: c for c in CATALOG}
        entries = [known.get(t.name) for t in tags]
        self._seasons = [c.season if c else None for c in entries]
        place = {t.name: n for n, t in enumerate(tags)}
        self._rivals = [
            (n, place[other]) for n, c in enumerate(entries) if c for other in c.unlike if other in place
        ]
        self._owner = np.repeat(np.arange(len(tags)), [len(t.phrases) for t in tags])
        self._cut = np.array([t.cutoff if t.cutoff is not None else SURE for t in tags], np.float32)
        self._in_season = -np.clip(self._cut - NO_HELP_BELOW, 0, -IN_SEASON)
        if tags:
            phrases = [phrase for t in tags for phrase in t.phrases]
            self._words = model.words(phrases) - everything_else(model)

    def score(self, photos: Vectors, days: list[date | None]) -> Vectors:
        """For each photo and tag, how far it is above (or below) what the tag needs."""
        if not self.tags:
            return np.empty((len(photos), 0), np.float32)
        each = photos @ self._words.T
        score = np.stack([each[:, self._owner == n].max(1) for n in range(len(self.tags))], axis=1) - self._cut
        if any(self._seasons):
            now = {d: festival_on(d) for d in set(days) if d is not None and is_known(d)}
            for row, day in enumerate(days):
                if day in now:
                    for n, season in enumerate(self._seasons):
                        if season:
                            score[row, n] -= self._in_season[n] if now[day] == season else OUT_OF_SEASON
        beaten = [(n, score[:, other] > score[:, n]) for n, other in self._rivals]
        for n, mask in beaten:
            score[mask, n] = -1
        return np.asarray(score, np.float32)
