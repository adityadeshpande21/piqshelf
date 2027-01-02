"""Hands files to macOS: the clipboard, AirDrop, Messages and Mail.

These need a small Mac program of their own with a running event loop, and PiqShelf's
window lives in another process, so each action runs as a short-lived helper:
`python -m photomanager.system.mac_share <action>` with the file paths as JSON on stdin.
"""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

SENT, CANCELLED, FAILED, UNAVAILABLE = 0, 3, 4, 5
_SERVICES = {
    "airdrop": "NSSharingServiceNameSendViaAirDrop",
    "messages": "NSSharingServiceNameComposeMessage",
    "mail": "NSSharingServiceNameComposeEmail",
}
_USER_CANCELLED = 3072  # NSUserCancelledError


class MacShareError(Exception):
    pass


def run_helper(action: str, paths: Sequence[Path]) -> bool:
    """Blocks until the action is finished. True if it went through, False if the user
    closed the window. Call it from a worker thread."""
    if sys.platform != "darwin":
        raise MacShareError("Sharing from here needs a Mac. Save the photos to a folder instead.")
    done = subprocess.run(
        [sys.executable, "-m", "photomanager.system.mac_share", action],
        input=json.dumps([str(p) for p in paths]),
        text=True,
        capture_output=True,
        check=False,
    )
    if done.returncode == SENT:
        return True
    if done.returncode == CANCELLED:
        return False
    if done.returncode == UNAVAILABLE:
        raise MacShareError("This isn't available on your Mac right now. Save the photos to a folder instead.")
    lines = done.stderr.strip().splitlines()
    raise MacShareError(lines[-1] if lines else "Something went wrong while sharing.")


def open_folder(folder: Path) -> None:
    if sys.platform == "darwin":
        subprocess.Popen(["open", str(folder)])


def reveal_in_finder(path: Path) -> None:
    """Opens a folder, or the folder of a file with the file selected."""
    if sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(path)] if path.is_file() else ["open", str(path)])


def _copy(urls: list[Any]) -> int:
    import AppKit

    board = AppKit.NSPasteboard.generalPasteboard()
    board.clearContents()
    return SENT if board.writeObjects_(urls) else FAILED


def _send(action: str, urls: list[Any]) -> int:
    import AppKit
    import objc
    from PyObjCTools import AppHelper

    outcome = [CANCELLED]

    class Delegate(AppKit.NSObject):  # type: ignore[misc]
        @objc.python_method
        def finish(self, code: int) -> None:
            outcome[0] = code
            AppHelper.stopEventLoop()

        def sharingService_didShareItems_(self, service: Any, items: Any) -> None:
            self.finish(SENT)

        def sharingService_didFailToShareItems_error_(self, service: Any, items: Any, error: Any) -> None:
            if error is not None and error.code() != _USER_CANCELLED:
                print(error.localizedDescription(), file=sys.stderr)
                self.finish(FAILED)
            else:
                self.finish(CANCELLED)

    app = AppKit.NSApplication.sharedApplication()
    app.setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)
    service = AppKit.NSSharingService.sharingServiceNamed_(getattr(AppKit, _SERVICES[action]))
    if service is None or not service.canPerformWithItems_(urls):
        return UNAVAILABLE
    delegate = Delegate.alloc().init()
    service.setDelegate_(delegate)

    def start() -> None:
        app.activateIgnoringOtherApps_(True)
        service.performWithItems_(urls)

    AppHelper.callAfter(start)
    AppHelper.runEventLoop(installInterrupt=True)
    return outcome[0]


def main(action: str) -> int:
    from Foundation import NSURL

    urls = [NSURL.fileURLWithPath_(p) for p in json.load(sys.stdin)]
    return _copy(urls) if action == "copy" else _send(action, urls)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
