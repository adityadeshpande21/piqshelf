from enum import StrEnum


class PhotoStatus(StrEnum):
    PENDING = "pending"
    INDEXED = "indexed"
    ERROR = "error"
    MISSING = "missing"
    FOLDER_MISSING = "folder_missing"


class TagSource(StrEnum):
    MANUAL = "manual"
    AUTO = "auto"


class JobKind(StrEnum):
    SCAN = "scan"
    SYNC = "sync"
    IMPORT = "import"
    EMBED = "embed"
    FACES = "faces"
    GROUP = "group"
    RENDER = "render"


class JobState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    PAUSED = "paused"
    DONE = "done"
    ERROR = "error"


class EmbedderState(StrEnum):
    LOADING = "loading"
    READY = "ready"
    UNAVAILABLE = "unavailable"


class FitMode(StrEnum):
    FILL = "fill"
    FIT = "fit"
