"""Synthetic release tests: all network calls are mapped to a local test fixture."""

import hashlib
import json
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import updates
from app_version import REPOSITORY, VERSION
from main import Home, application
from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton

DATA = b"SYNTHETIC_PACKAGE" * 4200
VERSION_NEXT = "31.2.3"


def metadata(version=VERSION_NEXT, body=DATA):
    tag = "v" + version
    name = f"BiDuan_Window_Setup_{version}_x64.exe"
    return {
        "tag_name": tag,
        "draft": False,
        "prerelease": False,
        "immutable": True,
        "assets": [
            {
                "name": name,
                "id": 12345,
                "state": "uploaded",
                "size": len(body),
                "digest": "sha256:" + hashlib.sha256(body).hexdigest(),
                "browser_download_url": f"https://github.com/{REPOSITORY}/releases/download/{tag}/{name}",
            }
        ],
    }


def parse(document):
    return updates.parse_release(json.dumps(document).encode())


class TestUpdateRules(unittest.TestCase):
    def test_exact_filenames_and_versions(self):
        self.assertIsNone(parse(metadata(VERSION)))
        self.assertIsNone(parse(metadata("1.0.0")))
        self.assertEqual(parse(metadata()).version, VERSION_NEXT)
        self.assertGreater(
            updates.version_tuple("1.10.0"), updates.version_tuple("1.9.9")
        )
        for bad in (
            "v1.2.3",
            "1.2.03",
            "33.1.1-alpha",
            "1.2.3.4",
            "../1.2.3",
            "65536.0.0",
            "",
            None,
        ):
            with self.subTest(bad=bad), self.assertRaises(updates.UpdateError):
                updates.version_tuple(bad)

    def test_only_final_immutable_releases(self):
        for change in (
            {"prerelease": True},
            {"draft": True},
            {"immutable": False},
            {"tag_name": "v1.3.0-beta"},
            {"assets": []},
            {"assets": metadata()["assets"] * 2},
        ):
            with self.subTest(change=change), self.assertRaises(updates.UpdateError):
                parse(metadata() | change)
        for change in (
            {"name": "../file.exe"},
            {"size": 0},
            {"size": True},
            {"size": 2**34},
            {"digest": "sha256:xyz"},
            {"state": "new"},
            {"browser_download_url": "https://example.invalid/x"},
        ):
            doc = metadata()
            doc["assets"][0].update(change)
            with self.subTest(change=change), self.assertRaises(updates.UpdateError):
                parse(doc)
        for raw in (b"<html>", b"[]", b" " * (updates.MAX_INDEX + 1)):
            with self.assertRaises(updates.UpdateError):
                updates.parse_release(raw)

    def test_redirect_policy(self):
        updates.validate_redirect(
            "https://release-assets.githubusercontent.com/file?temporary=1"
        )
        for url in (
            "http://github.com/bad",
            "file:///c:/foo",
            "https://github.com@outside.invalid/file",
            "https://github.com.evil.invalid/file",
            "https://127.0.0.1/file",
            "https://github.com:555/file",
        ):
            with self.subTest(url=url), self.assertRaises(updates.UpdateError):
                updates.validate_redirect(url)

    def test_binary_identity_and_command(self):
        with self.assertRaises(updates.UpdateError):
            updates.verify_identity(__file__, VERSION_NEXT)
        name = Path("D:/user files/biduan.exe")
        self.assertEqual(updates.install_command(name, False)[0], str(name))
        self.assertIn("/NORESTART", updates.install_command(name, False))
        self.assertIn("/BDREOPEN=1", updates.install_command(name, True))
        self.assertFalse(
            any(arg.startswith("/DIR") for arg in updates.install_command(name, False))
        )


class Source(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_GET(self):
        case = self.server.case
        case.hits.append(self.path)
        code, raw = 200, b""
        if self.path == "/index":
            code, raw = case.index_code, json.dumps(case.doc).encode()
        elif self.path == "/asset":
            if case.fail_asset:
                self.send_response(case.fail_asset)
                self.end_headers()
                return
            self.send_response(302)
            self.send_header("Location", case.redirect)
            self.end_headers()
            return
        elif self.path == "/api":
            code, raw = case.api_status, case.payload
            case.api_accept = self.headers.get("Accept")
        elif self.path == "/data":
            raw = case.payload
        else:
            code = 404
        self.send_response(code)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        try:
            self.wfile.write(raw)
        except OSError:
            pass


class TestUpdateFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = application()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Source)
        cls.worker = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join(3)

    def setUp(self):
        self.hits = []
        self.index_code = 200
        self.fail_asset = None
        self.api_status = 200
        self.api_accept = None
        self.doc = metadata()
        self.redirect = "https://release-assets.githubusercontent.com/unit"
        self.payload = DATA
        self.server.case = self
        self.temp = tempfile.TemporaryDirectory(prefix="bd-check-updates-")
        self.addCleanup(self.temp.cleanup)
        self.home = Home(Path(self.temp.name), False, True)
        self.home.show()
        self.home.step(3)
        self.u = self.home.updater
        self.assertFalse(self.u.supported or self.u.timer.isActive())
        self.u.supported = True
        self.home.render_updates()
        original = updates.Updater.request

        def local(updater, url):
            path = {
                updates.RELEASE_API: "index",
                metadata()["assets"][0]["browser_download_url"]: "asset",
                f"https://api.github.com/repos/{REPOSITORY}/releases/assets/12345": "api",
                "https://release-assets.githubusercontent.com/unit": "data",
            }[url]
            original(updater, f"http://127.0.0.1:{self.server.server_port}/{path}")

        self.enterContext(patch.object(updates.Updater, "request", local))

    def tearDown(self):
        if not self.home.quitting:
            with patch("main.QApplication.quit"):
                self.home.shutdown(allow_update=False)
        self.home.desktop.deleteLater()
        self.home.deleteLater()
        self.app.sendPostedEvents(None, QEvent.DeferredDelete)
        self.app.processEvents()

    def settle(self):
        until = time.monotonic() + 7
        while self.u.busy and time.monotonic() < until:
            time.sleep(0.008)
            QTest.qWait(20)
        self.assertFalse(self.u.busy)

    def test_auto_and_queued_launch(self):
        self.u.schedule()
        self.assertGreater(self.u.timer.remainingTime(), 30000)
        with patch.object(updates, "verify_identity") as identity:
            self.u.timer.timeout.emit()
            self.settle()
            self.assertTrue(self.u.ready, self.u.message)
            self.assertEqual(self.hits, ["/index", "/asset", "/data"])
            self.assertEqual(self.u.cache.read_bytes(), DATA)
            self.assertIn("立即更新", self.home.update_action.text())
            with (
                patch.object(updates, "installed", return_value=True),
                patch.object(updates.subprocess, "Popen") as run,
            ):
                self.assertTrue(self.u.apply())
                run.assert_called_once()
                self.assertIn("/BDREOPEN=0", run.call_args.args[0])
                self.assertFalse(self.u.apply())
            self.assertEqual(identity.call_count, 2)
            self.assertEqual(self.home.v.get("update_attempt"), VERSION_NEXT)

    def stage_and_watch(self):
        self.enterContext(patch.object(updates, "verify_identity"))
        self.enterContext(patch.object(updates, "installed", return_value=True))
        self.enterContext(patch("main.QApplication.quit"))
        run = self.enterContext(patch.object(updates.subprocess, "Popen"))
        self.u.check()
        self.settle()
        self.assertTrue(self.u.ready)
        run.assert_not_called()
        return run

    def test_explicit_quit_installs_once_without_reopening(self):
        run = self.stage_and_watch()
        quit_button = next(
            b
            for b in self.home.findChildren(QPushButton)
            if b.text().strip() == "退出彼端"
        )
        quit_button.click()
        self.assertTrue(self.home.quitting)
        self.home.shutdown(allow_update=False)
        run.assert_called_once()
        self.assertEqual(
            run.call_args.args[0], updates.install_command(self.u.cache, False)
        )

    def test_immediate_update_reopens_without_installing_twice(self):
        run = self.stage_and_watch()
        self.home.update_action.click()
        self.assertTrue(self.home.quitting)
        run.assert_called_once()
        self.assertEqual(
            run.call_args.args[0], updates.install_command(self.u.cache, True)
        )

    def test_system_shutdown_leaves_verified_update_pending(self):
        run = self.stage_and_watch()
        self.home.shutdown(allow_update=False)
        run.assert_not_called()
        self.assertTrue(self.u.ready and self.u.cache.is_file())

    def test_disabling_automatic_install_respects_user_exit(self):
        run = self.stage_and_watch()
        self.home.auto_update.click()
        self.assertFalse(self.u.automatic)
        self.home.shutdown()
        run.assert_not_called()
        self.assertTrue(self.u.cache.is_file())

    def test_disable_then_manual_and_recheck(self):
        QTest.mouseClick(self.home.auto_update, Qt.LeftButton)
        self.assertFalse(self.home.v.get("auto_update"))
        self.u.check()
        self.settle()
        self.assertEqual(self.hits, ["/index"])
        self.assertIn("下载新版", self.home.update_action.text())
        with patch.object(updates, "verify_identity"):
            self.u.action()
            self.settle()
        self.assertTrue(self.u.ready)
        self.assertFalse(self.u.timer.isActive())
        with self.u.cache.open("r+b") as f:
            f.write(b"x")
        with (
            patch.object(updates, "installed", return_value=True),
            patch.object(updates.subprocess, "Popen") as run,
        ):
            self.assertFalse(self.u.apply(reopen=True))
            run.assert_not_called()
        self.assertFalse(self.u.ready)

    def test_download_errors_do_not_stage_executable(self):
        for payload in (DATA + b"!", DATA[:-1], b"!" * len(DATA), DATA):
            self.payload = payload
            self.u.check()
            self.settle()
            self.assertFalse(self.u.ready or self.u.cache.exists())
            self.assertTrue(self.u.timer.isActive())
        self.assertNotIn("/api", self.hits)

    def test_api_download_is_bounded_and_uses_same_integrity_checks(self):
        self.fail_asset = 502
        self.api_status = 503
        self.u.check()
        self.settle()
        self.assertEqual(self.hits, ["/index", "/asset", "/api"])
        self.assertFalse(self.u.ready)
        self.api_status = 200
        self.payload = b"!" * len(DATA)
        self.u.check()
        self.settle()
        self.assertFalse(self.u.ready or self.u.cache.exists())
        self.payload = DATA
        with patch.object(updates, "verify_identity"):
            self.u.check()
            self.settle()
        self.assertEqual(self.api_accept, "application/octet-stream")
        self.assertTrue(self.u.ready)
        self.assertEqual(self.u.cache.read_bytes(), DATA)

    def test_no_retry_after_rate_limit_or_untrusted_asset_id(self):
        for code, asset_id in (
            (429, 12345),
            (403, 12345),
            (502, "../invalid"),
            (503, True),
        ):
            self.fail_asset = code
            self.doc["assets"][0]["id"] = asset_id
            self.u.check()
            self.settle()
            self.assertFalse(self.u.ready)
        self.assertNotIn("/api", self.hits)

    def test_staged_restart_reuses_verified_file_and_never_uses_saved_url(self):
        with patch.object(updates, "verify_identity"):
            self.u.check()
            self.settle()
        self.assertTrue(self.u.ready)
        self.u.ready = False
        self.u.release = None
        self.u.restore()
        self.assertTrue(self.u.ready)
        self.assertFalse(self.u.release.url)
        with (
            patch.object(updates, "verify_identity"),
            patch.object(updates, "installed", return_value=True),
            patch.object(updates.subprocess, "Popen") as run,
        ):
            self.assertTrue(self.u.apply(reopen=True, tray=True))
            self.assertIn("/BDREOPEN=2", run.call_args.args[0])
        self.assertIsNone(self.home.v.get("staged_update"))

    def test_missing_staged_release_is_not_installed(self):
        self.home.store(
            "staged_update", {"version": VERSION_NEXT, "size": 20, "digest": "a" * 64}
        )
        self.u.restore()
        self.assertFalse(self.u.ready)
        self.assertIsNone(self.home.v.get("staged_update"))
        self.assertEqual(self.home.v.get("next_update_check"), 0)

    def test_partial_cache_is_rejected_at_startup_without_touching_other_files(self):
        self.u.cache.parent.mkdir()
        self.u.cache.write_bytes(b"partial")
        neighbor = self.u.cache.parent / "other.bin"
        neighbor.write_bytes(b"keep")
        self.home.store(
            "staged_update", {"version": VERSION_NEXT, "size": 20, "digest": "a" * 64}
        )
        self.u.restore()
        self.assertFalse(self.u.ready or self.u.cache.exists())
        self.assertEqual(neighbor.read_bytes(), b"keep")

    def test_failed_install_clears_own_cache_and_postpones_automatic_retry(self):
        self.u.cache.parent.mkdir()
        self.u.cache.write_bytes(DATA)
        self.home.store("update_attempt", VERSION_NEXT)
        self.home.local_test = False
        with patch.object(updates, "installed", return_value=True):
            retry = updates.Updater(self.home)
        retry.stop()
        self.assertFalse(self.u.cache.exists())
        self.assertIn("未完成", retry.message)
        self.assertGreater(self.home.v.get("next_update_check"), time.time() + 21000)

    def test_progress_cancel_and_manual_retry(self):
        self.u.set_auto(False)
        self.u.check()
        self.settle()
        self.u.download()
        self.assertTrue(self.u.downloading)
        self.u.action()
        self.assertIn("下载已取消", self.u.message)
        self.assertFalse(self.u.cache.exists() or self.u.busy)
        notes = []
        self.u.changed.connect(lambda: notes.append(self.u.message))
        with patch.object(updates, "verify_identity"):
            self.u.action()
            self.settle()
        self.assertTrue(self.u.ready)
        self.assertTrue(any("MiB" in note for note in notes))

    def test_pause_cancel_and_recover(self):
        self.u.check()
        self.assertTrue(self.u.busy)
        self.u.action()
        self.assertFalse(self.u.busy)
        self.u.check()
        self.home.disconnect_net()
        self.assertFalse(self.u.busy or self.u.timer.isActive())
        self.home.disconnect_net()
        self.assertTrue(self.u.timer.isActive())
        self.assertIn("已恢复联网", self.u.message)
        self.doc = metadata(VERSION)
        self.u.check()
        self.settle()
        self.assertIn("已是最新", self.u.message)
        self.assertFalse(self.u.cache.exists())

    def test_missing_offline_and_untrusted_redirect_fail_closed(self):
        for status, msg in ((404, "暂无"), (429, "限制"), (502, "无法连接")):
            self.index_code = status
            self.u.check()
            self.settle()
            self.assertIn("尚无" if status == 404 else msg, self.u.message)
        self.index_code = 200
        self.redirect = "https://not-allowed.invalid/package.exe"
        self.u.check()
        self.settle()
        self.assertIn("不受信任", self.u.message)
        self.assertFalse(self.u.ready or self.u.cache.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
