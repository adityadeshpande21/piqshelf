from __future__ import annotations

from dataclasses import dataclass, field

from photomanager.ai import provider_factory
from photomanager.ai.protocols import EmbedderProvider, TaggerProvider
from photomanager.config.settings import Settings
from photomanager.data.album_repository import AlbumRepository
from photomanager.data.connection import get_read_connection, get_write_connection
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.schema import ensure_schema
from photomanager.data.tag_repository import TagRepository
from photomanager.search.semantic import SemanticSearcher
from photomanager.system.job_runner import JobRunner
from photomanager.system.source_monitor import SourceMonitor


@dataclass
class AppContext:
    settings: Settings
    runner: JobRunner
    tagger: TaggerProvider
    embedder: EmbedderProvider
    monitor: SourceMonitor
    _searcher: SemanticSearcher | None = field(default=None, init=False, repr=False)

    def read_repo(self) -> PhotoRepository:
        conn = get_read_connection(self.settings.db_path)
        return PhotoRepository(conn)

    def write_repo(self) -> PhotoRepository:
        conn = get_write_connection(self.settings.db_path)
        return PhotoRepository(conn)

    def tag_repo(self, repo: PhotoRepository | None = None) -> TagRepository:
        conn = repo._conn if repo else get_write_connection(self.settings.db_path)
        return TagRepository(conn)

    def album_repo(self, repo: PhotoRepository | None = None) -> AlbumRepository:
        conn = repo._conn if repo else get_write_connection(self.settings.db_path)
        return AlbumRepository(conn)

    def searcher(self) -> SemanticSearcher:
        """Lazily built on first semantic query and cached. Call invalidate_searcher()
        after an embedding pass completes so the next query rebuilds the matrix."""
        if self._searcher is None:
            self._searcher = SemanticSearcher(self.read_repo())
        return self._searcher

    def invalidate_searcher(self) -> None:
        self._searcher = None


def create_context() -> AppContext:
    settings = Settings.load()
    runner = JobRunner()
    tagger: TaggerProvider = provider_factory.select_tagger()
    embedder: EmbedderProvider = provider_factory.select_embedder(settings)
    monitor = SourceMonitor(settings)

    if settings.source_path is not None and settings.db_path.exists():
        conn = get_write_connection(settings.db_path)
        ensure_schema(conn)
        conn.close()

    return AppContext(
        settings=settings, runner=runner, tagger=tagger, embedder=embedder, monitor=monitor
    )
