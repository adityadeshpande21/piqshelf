from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

from photomanager.config.constants import SUPPORTED_EXTENSIONS

_SKIP_DIRS = {".photoindex", ".Trash", ".DS_Store"}


def scan_tree(root: Path) -> Iterator[Path]:
    """Yield all supported photo files under root, skipping hidden index dirs."""
    stack = [root]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    if entry.is_dir(follow_symlinks=False):
                        if entry.name not in _SKIP_DIRS and not entry.name.startswith("."):
                            stack.append(Path(entry.path))
                    elif entry.is_file(follow_symlinks=False):
                        path = Path(entry.path)
                        if path.suffix.lower() in SUPPORTED_EXTENSIONS:
                            yield path
        except PermissionError:
            continue
