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
    IMPORT = "import"
    LOOK = "look"  # what each photo shows, for tags and search by description
    TAG = "tag"
    EVENTS = "events"
    FACES = "faces"
    GROUP = "group"
    RENDER = "render"


class JobState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    PAUSED = "paused"
    DONE = "done"
    ERROR = "error"
    STOPPED = "stopped"


class ScanMode(StrEnum):
    NEW = "new"  # new, changed, moved and missing photos
    ALL = "all"  # the same, and every other photo is read again too


class FitMode(StrEnum):
    FILL = "fill"
    FIT = "fit"
