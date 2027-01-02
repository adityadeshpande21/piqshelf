import json
import subprocess
import sys
import types
from datetime import UTC, datetime
from pathlib import Path

import pytest
from PIL import Image

from photomanager.ai.null_provider import NullTagger
from photomanager.config.settings import Settings
from photomanager.data.connection import get_write_connection
from photomanager.data.people_repository import PeopleRepository
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.schema import ensure_schema
from photomanager.data.share_repository import ShareRepository
from photomanager.domain.faces import FoundFace
from photomanager.indexing.pipeline import process_file
from photomanager.services import share
from photomanager.system import mac_share


class Library:
    def __init__(self, tmp: Path) -> None:
        self.root = tmp / "drive"
        self.root.mkdir()
        self.settings = Settings(source_path=self.root)
        self.settings.photoindex_dir.mkdir()
        self.conn = get_write_connection(self.settings.db_path)
        ensure_schema(self.conn)
        self.photos, self.people = PhotoRepository(self.conn), PeopleRepository(self.conn)
        self.shares = ShareRepository(self.conn)
        self.aai = self.people.create("Aai")

    def add(self, name: str, size: tuple[int, int] = (4000, 3000), person: int | None = None) -> int:
        """A photo from a phone held upright, with everything a phone writes into it."""
        exif = Image.Exif()
        exif[274] = 6
        exif[271], exif[272] = "Apple", "iPhone 15"
        exif.get_ifd(0x8769)[36867] = "2024:05:01 10:20:30"
        exif.get_ifd(0x8769)[0xA431] = "SERIAL123"
        gps = exif.get_ifd(0x8825)
        gps[1], gps[2], gps[3], gps[4] = "N", (18.0, 31.0, 12.0), "E", (73.0, 51.0, 0.0)
        img = Image.new("RGB", size, (0, 0, 200))
        img.paste((220, 0, 0), (0, 0, size[0] // 2, size[1] // 2))
        path = self.root / name
        path.parent.mkdir(exist_ok=True)
        img.save(path, exif=exif, comment=name, xmp=b"<x>Aai at home, Pune</x>")
        photo = process_file(path, self.photos, NullTagger(), self.settings, self.conn)
        self.people.record([(photo.id, [FoundFace(0.1, 0.1, 0.2, 0.2, 0.9, 100, 0, bytes(256))])])
        self.people.assign(self.people.faces_in(photo.id)[0].id, person or self.aai)
        return photo.id


@pytest.fixture
def lib(tmp_path: Path) -> Library:
    return Library(tmp_path)


def test_copies_are_upright_and_private(lib: Library, tmp_path: Path) -> None:
    ids = [lib.add("a.jpg"), lib.add("sub/A.jpg"), lib.add("दिवाळी 2024.jpg", (800, 600))]
    before = {p: p.read_bytes() for p in lib.root.rglob("*.jpg") if ".piqshelf" not in p.parts}
    seen: list[tuple[int, int]] = []
    out = share.prepare(lib.shares.photos(ids), tmp_path / "out", share.PHONE, lambda *p: seen.append(p))

    assert [f.name for f in out.files] == ["a.jpg", "A 2.jpg", "दिवाळी 2024.jpg"]
    assert out.photo_ids == ids and out.failed == 0 and seen[-1] == (3, 3)
    for path, long_side in zip(out.files, (2560, 2560, 800), strict=True):
        raw = path.read_bytes()
        for secret in (b"SERIAL123", b"iPhone", b"Pune", b"Apple"):
            assert secret not in raw
        with Image.open(path) as img:
            exif = img.getexif()
            assert img.size[1] == long_side  # portrait, and stored that way
            assert 274 not in exif and not exif.get_ifd(0x8825)
            assert exif.get_ifd(0x8769)[36867] == "2024:05:01 10:20:30"
            r, _, b = img.convert("RGB").getpixel((img.width - 20, 20))
            assert r > 150 > b  # the top left corner of the sideways original is now top right
        assert datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M") == "2024-05-01 10:20"
    assert {p: p.read_bytes() for p in before} == before

    full = share.prepare(lib.shares.photos(ids[:1]), tmp_path / "out", share.FULL)
    assert full.files[0].name == "a 2.jpg" or full.files[0].name == "a 3.jpg"  # nothing is replaced
    with Image.open(full.files[0]) as img:
        assert img.size == (3000, 4000)


def test_unreadable_photos_are_reported(lib: Library, tmp_path: Path) -> None:
    ids = [lib.add("a.jpg"), lib.add("b.jpg")]
    (lib.root / "b.jpg").unlink()
    out = share.prepare(lib.shares.photos(ids), tmp_path / "out")
    assert len(out.files) == 1 and out.failed == 1 and out.photo_ids == ids[:1]
    assert [p.name for p in (tmp_path / "out").iterdir()] == ["a.jpg"]


def test_only_new_photos_next_time(lib: Library) -> None:
    first = [lib.add("a.jpg"), lib.add("b.jpg")]
    assert lib.shares.new_counts() == {} and lib.shares.last_sent(lib.aai) is None
    assert sorted(lib.shares.photo_ids(lib.aai, only_new=True)) == first

    share.mark_sent(lib.aai, first, lib.shares)
    assert lib.shares.photo_ids(lib.aai, only_new=True) == []
    assert lib.shares.new_counts() == {lib.aai: 0}
    third = lib.add("c.jpg")
    assert lib.shares.photo_ids(lib.aai, only_new=True) == [third]
    assert lib.shares.new_counts() == {lib.aai: 1}
    assert len(lib.shares.photo_ids(lib.aai, only_new=False)) == 3
    sent = lib.shares.last_sent(lib.aai)
    assert sent is not None and abs((sent - datetime.now(tz=UTC)).total_seconds()) < 5


def test_history_follows_when_people_are_joined(lib: Library) -> None:
    other = lib.people.create("Aaai")
    a, b = lib.add("a.jpg"), lib.add("b.jpg", person=other)
    share.mark_sent(lib.aai, [a], lib.shares)
    share.mark_sent(other, [b], lib.shares)
    lib.people.merge(other, into=lib.aai)
    assert lib.shares.photo_ids(lib.aai, only_new=True) == []


def test_folders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import os

    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    settings = Settings()
    old = settings.outbox_dir / "old"
    old.mkdir(parents=True)
    os.utime(old, (1, 1))
    recent = settings.outbox_dir / "recent"
    recent.mkdir()
    folder = share.outbox(settings, "आई / Aai")
    assert folder.parent == settings.outbox_dir and folder.name.startswith("आई Aai 2")
    assert not old.exists() and recent.exists()
    assert share.folder_for(tmp_path, "Aai").name == "Aai"
    (tmp_path / "Aai").mkdir()
    assert share.folder_for(tmp_path, "Aai").name == "Aai 2"
    assert share.folder_for(tmp_path, "../..").parent == tmp_path


# ---- the Mac helper, with stand-ins for Apple's frameworks ----


class Board:
    def __init__(self) -> None:
        self.items: list[str] = ["old"]

    def clearContents(self) -> None:
        self.items = []

    def writeObjects_(self, urls: list[str]) -> bool:
        self.items = urls
        return True


@pytest.fixture
def mac(monkeypatch: pytest.MonkeyPatch) -> types.SimpleNamespace:
    board, state = Board(), types.SimpleNamespace(outcome="sent", available=True, sent=None, service=None)
    queue: list = []

    class NSObject:
        @classmethod
        def alloc(cls):  # type: ignore[no-untyped-def]
            return cls()

        def init(self):  # type: ignore[no-untyped-def]
            return self

    class Service:
        def canPerformWithItems_(self, urls: list[str]) -> bool:
            return state.available

        def setDelegate_(self, delegate: object) -> None:
            self.delegate = delegate

        def performWithItems_(self, urls: list[str]) -> None:
            state.sent = urls
            error = types.SimpleNamespace(
                code=lambda: 3072 if state.outcome == "cancelled" else 1, localizedDescription=lambda: "No Wi-Fi"
            )
            if state.outcome == "sent":
                queue.append(lambda: self.delegate.sharingService_didShareItems_(self, urls))
            else:
                queue.append(lambda: self.delegate.sharingService_didFailToShareItems_error_(self, urls, error))

    def named(service: str) -> Service:
        state.service = service
        return Service()

    app = types.SimpleNamespace(setActivationPolicy_=lambda p: None, activateIgnoringOtherApps_=lambda b: None)
    appkit = types.SimpleNamespace(
        NSObject=NSObject,
        NSPasteboard=types.SimpleNamespace(generalPasteboard=lambda: board),
        NSApplication=types.SimpleNamespace(sharedApplication=lambda: app),
        NSApplicationActivationPolicyAccessory=1,
        NSSharingService=types.SimpleNamespace(sharingServiceNamed_=named),
        NSSharingServiceNameSendViaAirDrop="airdrop!",
        NSSharingServiceNameComposeMessage="messages!",
        NSSharingServiceNameComposeEmail="mail!",
    )

    def loop(installInterrupt: bool = False) -> None:
        while queue:
            queue.pop(0)()

    helper = types.SimpleNamespace(callAfter=queue.append, runEventLoop=loop, stopEventLoop=lambda: None)
    for name, module in {
        "AppKit": appkit,
        "objc": types.SimpleNamespace(python_method=lambda f: f),
        "PyObjCTools": types.SimpleNamespace(AppHelper=helper),
        "Foundation": types.SimpleNamespace(NSURL=types.SimpleNamespace(fileURLWithPath_=lambda p: f"file:{p}")),
    }.items():
        monkeypatch.setitem(sys.modules, name, module)
    import io

    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(["/a b.jpg", "/आई.jpg"])))
    state.board = board
    return state


def test_helper_copies_files(mac: types.SimpleNamespace) -> None:
    assert mac_share.main("copy") == mac_share.SENT
    assert mac.board.items == ["file:/a b.jpg", "file:/आई.jpg"]


@pytest.mark.parametrize(
    ("outcome", "code"),
    [("sent", mac_share.SENT), ("cancelled", mac_share.CANCELLED), ("failed", mac_share.FAILED)],
)
def test_helper_reports_what_happened(mac: types.SimpleNamespace, outcome: str, code: int) -> None:
    mac.outcome = outcome
    assert mac_share.main("airdrop") == code
    assert mac.service == "airdrop!" and len(mac.sent) == 2


def test_helper_when_a_service_is_missing(mac: types.SimpleNamespace) -> None:
    mac.available = False
    assert mac_share.main("messages") == mac_share.UNAVAILABLE


@pytest.mark.parametrize(
    ("code", "result"), [(mac_share.SENT, True), (mac_share.CANCELLED, False), (mac_share.FAILED, "No Wi-Fi"), (mac_share.UNAVAILABLE, "folder")]
)
def test_run_helper(monkeypatch: pytest.MonkeyPatch, code: int, result: object) -> None:
    calls = []

    def fake(args, **kw):  # type: ignore[no-untyped-def]
        calls.append((args[1:], json.loads(kw["input"])))
        return subprocess.CompletedProcess(args, code, "", "warning\nNo Wi-Fi\n")

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(subprocess, "run", fake)
    if isinstance(result, bool):
        assert mac_share.run_helper("airdrop", [Path("/a b.jpg")]) is result
    else:
        with pytest.raises(mac_share.MacShareError, match=str(result)):
            mac_share.run_helper("airdrop", [Path("/a b.jpg")])
    assert calls == [(["-m", "photomanager.system.mac_share", "airdrop"], ["/a b.jpg"])]


def test_not_on_a_mac(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    with pytest.raises(mac_share.MacShareError, match="needs a Mac"):
        mac_share.run_helper("copy", [])
