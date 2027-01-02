from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

Progress = Callable[[int, int], None]


class ModelError(Exception):
    """Carries a message for the user."""


@dataclass(frozen=True)
class ModelFile:
    name: str
    url: str
    size: int
    sha256: str


def fetch(files: tuple[ModelFile, ...], folder: Path, on_progress: Progress, what: str) -> None:
    """Downloads each file once. A file only gets its name after its contents were checked, and
    a download that was cut short carries on where it stopped."""
    import httpx

    folder.mkdir(parents=True, exist_ok=True)
    total = sum(f.size for f in files)
    done = 0
    for file in files:
        target, part = folder / file.name, folder / f"{file.name}.part"
        if target.is_file():
            done += file.size
            continue
        have = part.stat().st_size if part.is_file() else 0
        if have >= file.size:
            part.unlink()
            have = 0
        try:
            headers = {"Range": f"bytes={have}-"} if have else {}
            with httpx.stream("GET", file.url, follow_redirects=True, timeout=30, headers=headers) as response:
                response.raise_for_status()
                if response.status_code != 206:
                    have = 0
                done += have
                with part.open("ab" if have else "wb") as out:
                    for block in response.iter_bytes(1 << 18):
                        out.write(block)
                        done += len(block)
                        on_progress(done, total)
        except httpx.HTTPStatusError as exc:
            busy = exc.response.status_code == 429
            raise ModelError(
                "The download site is busy. Try again in a few minutes."
                if busy
                else f"{what} couldn't be downloaded. Please try again later."
            ) from exc
        except httpx.HTTPError as exc:
            raise ModelError(
                f"{what} couldn't be downloaded. Check your internet connection and try again."
            ) from exc
        digest = hashlib.sha256()
        with part.open("rb") as check:
            while block := check.read(1 << 20):
                digest.update(block)
        if digest.hexdigest() != file.sha256:
            part.unlink(missing_ok=True)
            raise ModelError(f"{what} arrived damaged. Please try again.")
        part.replace(target)
