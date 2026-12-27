"""Replay the actual package through a loopback-only publisher. Never executes the installer."""

import hashlib
import json
import shutil
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import updates
from app_version import REPOSITORY, VERSION
from main import Home, application
from PySide6.QtCore import QEventLoop, QTimer


def verify(package):
    updates.verify_identity(package, VERSION)
    assert package.name == f"BiDuan_Window_Setup_{VERSION}_x64.exe"
    with package.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    filename = package.name
    url = f"https://github.com/{REPOSITORY}/releases/download/v{VERSION}/{filename}"
    size = package.stat().st_size
    index = json.dumps(
        {
            "tag_name": "v" + VERSION,
            "draft": False,
            "prerelease": False,
            "immutable": True,
            "assets": [
                {
                    "name": filename,
                    "state": "uploaded",
                    "size": size,
                    "digest": "sha256:" + digest,
                    "browser_download_url": url,
                }
            ],
        }
    ).encode()
    calls = []

    class Local(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            calls.append(self.path)
            self.send_response(200)
            self.send_header(
                "Content-Length", str(len(index) if self.path == "/latest" else size)
            )
            self.end_headers()
            if self.path == "/latest":
                self.wfile.write(index)
            elif self.path == "/package":
                with package.open("rb") as stream:
                    shutil.copyfileobj(stream, self.wfile, 1024 * 256)

    app = application()
    with (
        tempfile.TemporaryDirectory(prefix="bd-update-probe-") as base,
        ThreadingHTTPServer(("127.0.0.1", 0), Local) as server,
    ):
        server.daemon_threads = True
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        h = Home(Path(base), False, True)
        u = h.updater
        assert not u.supported
        u.supported = True
        h.step(3)
        h.show()
        original = updates.Updater.request
        parse = updates.parse_release

        def request(updater, source):
            endpoint = {updates.RELEASE_API: "latest", url: "package"}[source]
            original(updater, f"http://127.0.0.1:{server.server_port}/{endpoint}")

        loop = QEventLoop()
        refresh = QTimer()
        refresh.setInterval(50)
        ticks = []

        def sample():
            ticks.append(time.monotonic())
            if not u.busy or ticks[-1] - ticks[0] >= 180:
                loop.quit()

        refresh.timeout.connect(sample)
        try:
            with (
                patch.object(updates.Updater, "request", request),
                patch.object(
                    updates, "parse_release", lambda raw: parse(raw, current="1.2.0")
                ),
            ):
                refresh.start()
                u.check()
                loop.exec()
                refresh.stop()
            assert u.ready, u.message
            assert calls == ["/latest", "/package"]
            assert u.cache.stat().st_size == size
            with updates.locked_installer(u.cache, u.release):
                assert u.release.version == VERSION
            print(
                "PASS: staged and verified",
                size,
                "bytes /",
                len(ticks),
                "UI ticks /",
                round(ticks[-1] - ticks[0], 2),
                "s",
            )
            print("SHA256", digest.upper())
        finally:
            server.shutdown()
            worker.join(5)
            h.shutdown(allow_update=False)
            app.processEvents()


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve(strict=True))
