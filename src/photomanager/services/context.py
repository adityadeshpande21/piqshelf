from __future__ import annotations

from dataclasses import dataclass

from photomanager.ai import provider_factory
from photomanager.config.settings import Settings
from photomanager.data.album_repository import AlbumRepository
from photomanager.data.connection import get_read_connection, get_write_connection
from photomanager.data.people_repository import PeopleRepository
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.print_repository import PrintAlbumRepository
from photomanager.data.share_repository import ShareRepository
from photomanager.data.tag_repository import TagRepository
from photomanager.services import sources as sources_svc
from photomanager.services.views import Views
from photomanager.services.work import Work
from photomanager.system.job_runner import JobRunner
from photomanager.system.source_monitor import SourceMonitor


@dataclass
class AppContext:
    settings: Settings
    runner: JobRunner
    work: Work
    views: Views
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

    def print_repo(self, repo: PhotoRepository | None = None) -> PrintAlbumRepository:
        conn = repo._conn if repo else get_write_connection(self.settings.db_path)
        return PrintAlbumRepository(conn)

    def people_repo(self, repo: PhotoRepository | None = None) -> PeopleRepository:
        conn = repo._conn if repo else get_write_connection(self.settings.db_path)
        return PeopleRepository(conn)

    def share_repo(self, repo: PhotoRepository | None = None) -> ShareRepository:
        conn = repo._conn if repo else get_write_connection(self.settings.db_path)
        return ShareRepository(conn)


def create_context() -> AppContext:
    settings = Settings.load()
    runner, monitor = JobRunner(), SourceMonitor()
    model = provider_factory.select_picture_model(settings)
    sources_svc.open_library(settings)
    sources_svc.refresh(settings, monitor)
    return AppContext(
        settings=settings,
        runner=runner,
        work=Work(settings, runner, provider_factory.select_face_finder(settings), model),
        views=Views(settings, model),
        monitor=monitor,
    )
