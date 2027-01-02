from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

from photomanager.config.constants import SUPPORTED_EXTENSIONS

_SKIP_DIRS = {".piqshelf", ".Trash", ".DS_Store"}


def scan_files(root: Path) -> Iterator[tuple[str, int, int]]:
    """(path, mtime, size) of every photo in a folder and below, without hidden folders."""
    stack = [os.fspath(root)]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    if entry.name.startswith("."):
                        continue  # hidden, or the "._name" files a Mac leaves on other drives
                    if entry.is_dir(follow_symlinks=False):
                        if entry.name not in _SKIP_DIRS:
                            stack.append(entry.path)
                    elif (
                        os.path.splitext(entry.name)[1].lower() in SUPPORTED_EXTENSIONS
                        and entry.is_file(follow_symlinks=False)
                    ):
                        st = entry.stat(follow_symlinks=False)
                        yield entry.path, st.st_mtime_ns // 1_000_000_000, st.st_size
        except OSError:
            continue  # not allowed in, or gone while looking


def scan_tree(root: Path) -> Iterator[Path]:
    """Every photo file in a folder and below."""
    for path, _, _ in scan_files(root):
        yield Path(path)
