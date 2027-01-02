"""Which photo folders can be read right now, and where they are. A drive is recognised by
its own id, so it is found again after being renamed or mounted under another name."""

from __future__ import annotations

import os
import plistlib
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from photomanager.domain.entities import Source

_VOLUMES = Path("/Volumes")


@dataclass(frozen=True)
class Volume:
    id: str | None
    name: str
    mount: Path


def volume_of(path: Path) -> Volume | None:
    """The drive that holds this folder. None where drives can't be told apart (not a Mac)."""
    if sys.platform != "darwin":
        return None
    mount = path
    while not os.path.ismount(mount):
        mount = mount.parent
    done = subprocess.run(
        ["diskutil", "info", "-plist", os.fspath(mount)], capture_output=True, check=False
    )
    if done.returncode:
        return Volume(None, mount.name, mount)
    try:
        info = plistlib.loads(done.stdout)
    except plistlib.InvalidFileException:
        return Volume(None, mount.name, mount)
    return Volume(info.get("VolumeUUID"), info.get("VolumeName") or mount.name, mount)


def _is_dir(path: Path) -> bool:
    try:
        return path.is_dir()
    except OSError:
        return False


class SourceMonitor:
    """Asked every few seconds, so it looks up drive ids only when something changed."""

    def __init__(self) -> None:
        self._searched: frozenset[str] | None = None

    def locate(self, source: Source) -> Path | None:
        """Where the folder is now, or None while its drive is not connected."""
        if _is_dir(source.path):
            if source.connected or not source.volume_id:
                return source.path
            here = volume_of(source.path)
            if here is None or here.id in (None, source.volume_id):
                return source.path
            # Another drive is using the old name; ours may still be there under a new one.
        if not source.volume_id or not source.inside:
            return None
        try:
            mounted = frozenset(os.listdir(_VOLUMES))
        except OSError:
            return None
        if mounted == self._searched:
            return None
        for name in mounted:
            mount = _VOLUMES / name
            volume = volume_of(mount) if os.path.ismount(mount) else None
            if volume is not None and volume.id == source.volume_id:
                folder = mount / source.inside
                if _is_dir(folder):
                    return folder
        return None

    def done_searching(self) -> None:
        """Call after asking about every folder: don't search the same drives again."""
        try:
            self._searched = frozenset(os.listdir(_VOLUMES))
        except OSError:
            self._searched = None
