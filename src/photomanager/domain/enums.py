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
    EMBED = "embed"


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
