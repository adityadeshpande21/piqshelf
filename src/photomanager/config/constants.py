SCHEMA_VERSION = 8

# What was read from a photo, and how. Photos stored by an older version are read again
# once, keeping their tags, albums and favorites. 1: upright thumbnails, HEIC details.
META_VERSION = 1

RAW_EXTENSIONS: frozenset[str] = frozenset({
    ".cr3", ".cr2", ".crw",  # Canon
    ".nef", ".nrw",  # Nikon
    ".arw", ".srf", ".sr2",  # Sony
    ".dng",  # Adobe, Apple ProRAW, Samsung, Google, Leica, Ricoh, DJI
    ".raf",  # Fujifilm
    ".rw2", ".rwl",  # Panasonic, Leica
    ".orf",  # Olympus
    ".pef",  # Pentax
    ".srw",  # Samsung
    ".3fr", ".fff", ".iiq", ".mos", ".mrw", ".erf", ".x3f", ".kdc", ".dcr", ".mef",
})
SUPPORTED_EXTENSIONS: frozenset[str] = RAW_EXTENSIONS | {
    ".jpg", ".jpeg", ".png", ".heic", ".heif", ".hif", ".tif", ".tiff", ".webp",
}

# 512px so tiles stay crisp on Retina (2x) displays at ~200 CSS-px cell widths
THUMB_SIZE: tuple[int, int] = (512, 512)
SCHEMA_VERSION_KEY = "schema_version"
FACES_STALE_KEY = "faces_to_group"
FACES_SORTED_KEY = "faces_sorted"  # "<newest face placed>,<newest face at the last full sort>"
TAGS_STALE_KEY = "tags_to_redo"  # the list of tags changed since the photos were last tagged
VECTOR_SIZE = 768  # numbers per photo from the picture model
