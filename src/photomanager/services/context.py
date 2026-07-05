from __future__ import annotations

from dataclasses import dataclass

from photomanager.ai.null_provider import NullTagger
from photomanager.ai.protocols import TaggerProvider
from photomanager.config.settings import Settings
from photomanager.data.album_repository import AlbumRepository
from photomanager.data.connection import get_read_connection, get_write_connection
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.schema import ensure_schema
from photomanager.data.tag_repository import TagRepository
from photomanager.system.job_runner import JobRunner
from photomanager.system.source_monitor import SourceMonitor


@dataclass
class AppContext:
    settings: Settings
    runner: JobRunner
    tagger: TaggerProvider
    monitor: SourceMonitor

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


def create_context() -> AppContext:
    settings = Settings.load()
    runner = JobRunner()
    tagger: TaggerProvider = NullTagger()
    monitor = SourceMonitor(settings)

    if settings.source_path is not None and settings.db_path.exists():
        conn = get_write_connection(settings.db_path)
        ensure_schema(conn)
        conn.close()

    return AppContext(settings=settings, runner=runner, tagger=tagger, monitor=monitor)
