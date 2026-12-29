"""GUI tests using a synthetic local relay. No public connection or user files."""

import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from local_relay import Relay
from main import Home, application
from motion import (
    ASSETS,
    CLIPS,
    MEDIA,
    PINK,
    POOL,
    ROLE,
    STATUS_CLIPS,
    neutral,
    original,
    poster,
    sequence,
)
from PySide6.QtCore import QEvent, QPoint, QSize, Qt
from PySide6.QtGui import QIcon, QMovie
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel, QSystemTrayIcon


class TestWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = application()
        cls.base = Path(__file__).resolve().parents[1] / "artifacts" / "station"
        cls.base.mkdir(exist_ok=True, parents=True)

    def setUp(self):
        self.work = Path(tempfile.mkdtemp(prefix="bd-window-"))
        self.relay = None
        self.windows = []
        self.h = self.make("a")

    def make(self, name):
        h = Home(self.work / name, False, True)
        self.windows.append(h)
        h.show()
        QTest.qWait(70)
        return h

    def stop(self, h):
        h.stop_scan()
        h.courier.shutdown()
        h.timer.stop()
        h.quitting = True
        h.desktop.hide()
        h.hide()
        h.v.close()
        h.desktop.deleteLater()
        h.deleteLater()
        self.windows.remove(h)
        self.app.sendPostedEvents(None, QEvent.DeferredDelete)
        self.app.processEvents()

    def tearDown(self):
        for h in list(self.windows):
            self.stop(h)
        if self.relay:
            self.relay.close()

    def tap(self, button):
        self.assertTrue(button.isEnabled())
        self.assertTrue(button.isVisible())
        QTest.mouseClick(button, Qt.LeftButton)
        self.app.processEvents()

    def wait(self, fn, seconds=8):
        deadline = time.monotonic() + seconds
        while not fn() and time.monotonic() < deadline:
            # QTest.qWait may hold Python's GIL while a background indexer needs it.
            time.sleep(0.005)
            QTest.qWait(25)
        self.assertTrue(fn())

    def shot(self, h, name):
        self.app.processEvents()
        if hasattr(h, "banner"):
            h.banner.hide()
        h.grab().save(str(self.base / (name + ".png")))

    def pair(self):
        self.relay = Relay()
        a = self.h
        b = self.make("b")
        for idx, h in enumerate((a, b)):
            self.tap(h.switch)
            h.relay.setText(self.relay.url)
            self.tap(h.actors[idx])
            h.name.setText("小红" if idx else "小明")
            self.assertFalse(h.begin.isEnabled())
            h.consent.setChecked(True)
            if idx:
                self.tap(h.modes[1])
                h.entry.setText(a.link.code)
            self.tap(h.begin)
        self.wait(lambda: a.link.box and b.link.box)
        self.assertEqual(a.link.fingerprint, b.link.fingerprint)
        self.tap(a.confirm_btn)
        self.wait(lambda: b.link.state["theirs"])
        self.assertFalse(b.link.paired)
        self.tap(b.confirm_btn)
        self.wait(
            lambda: (
                a.link.paired
                and b.link.paired
                and a.link.state["peer_ready"]
                and b.link.state["peer_ready"]
            )
        )
        self.assertFalse(a.shared or b.shared)
        return a, b

    def test_ui_send_replay_reply_and_disconnect(self):
        a, b = self.pair()
        self.assertEqual(a.tabs.currentIndex(), 0)
        self.tap(a.tiles["flower"])
        self.assertFalse(a.v.rows(a.bound))
        a.draft.setText("到家啦，你先忙。")
        self.tap(a.send_btn)
        self.wait(lambda: b.unread and a.v.rows(a.bound)[0]["state"] == "received")
        self.assertFalse(a.draft.text())
        self.assertTrue(b.desktop.has_mail())
        self.assertNotIn("到家", b.mail_hint.text())
        self.shot(b, "paired")
        self.tap(b.go)
        self.assertEqual(b.body.toPlainText(), "到家啦，你先忙。")
        self.tap(b.replay)
        self.assertEqual(b.letter_player.key, "flower")
        self.assertEqual(b.desktop.player.key, "flower")
        self.shot(b, "mail-open")
        self.assertEqual(b.unread, 0)
        self.tap(b.return_hug)
        self.wait(lambda: a.unread)
        self.tap(a.go)
        self.assertEqual(a.letter_player.key, "hug")
        self.tap(a.up)
        self.shot(a, "letters")
        self.tap(b.switch)
        self.shot(b, "two-people")
        self.tap(b.pause_net)
        self.assertTrue(b.courier.paused)
        self.tap(b.nav[2])
        b.box.setPlainText("重连才会看到")
        self.tap(b.post)
        self.assertEqual(b.v.rows(b.link.room)[0]["state"], "pending")
        self.stop(b)
        b = self.make("b")
        self.assertTrue(b.courier.paused)
        self.assertEqual(a.unread, 0)
        self.tap(b.switch)
        self.tap(b.pause_net)
        self.wait(lambda: a.unread == 1)
        self.assertEqual(a.v.rows(a.link.room)[0]["body"], "重连才会看到")
        self.assertTrue(all("重连" not in p["message"] for p in self.relay.sent))

    def test_ui_status_quiet_expiry_and_remote_end(self):
        a, b = self.pair()
        self.tap(b.nav[3])
        self.tap(b.follows[1])
        a.choose_status("工作")
        self.assertFalse(b.display())
        self.tap(a.switch)
        a.sharing.click()
        a.choose_status("吃饭")
        self.wait(lambda: b.display() == "吃饭")
        self.assertEqual(b.desktop.actor, 1)
        self.assertIn(b.desktop.last, PINK["吃饭"])
        a.choose_status("洗澡")
        self.wait(lambda: b.display() == "洗澡")
        self.assertFalse(b.desktop.player.key)
        self.assertEqual(b.desktop.pix.cacheKey(), neutral(1).cacheKey())
        self.assertNotIn("洗澡", b.follow_note.text() + b.status_btn.text())
        a.choose_status("工作")
        self.wait(lambda: b.desktop.player.key in PINK["工作"])
        self.assertNotIn("工作", b.follow_note.text() + b.status_btn.text())
        self.tap(b.toggle)
        a.send("hug")
        self.wait(lambda: b.unread)
        self.assertFalse(b.desktop.has_mail())
        self.assertFalse(b.desktop.player.timer.isActive())
        self.assertFalse(b.desktop.idle.isActive())
        a.sharing.click()
        self.wait(lambda: not b.display())
        a.courier.break_pair()
        self.wait(lambda: not b.link.state)
        self.assertFalse(b.follow or b.shared)
        self.assertTrue(b.v.get("archives"))
        self.tap(b.nav[2])
        b.select_archive(b.v.get("archives")[0])
        b.open_letter(b.v.rows(b.archive)[0]["ident"])
        self.assertFalse(b.return_hug.isVisible())
        self.assertFalse(b.box.isVisible())

    def test_arrival_respects_privacy_and_does_not_consume_mail(self):
        a, b = self.pair()
        self.assertFalse(b.play_new.isChecked())
        b.desktop.rest()
        a.send("flower")
        self.wait(lambda: b.unread == 1)
        self.assertFalse(b.desktop.player.key)
        self.tap(b.nav[3])
        self.tap(b.play_new)
        self.assertTrue(b.play_new.isChecked() and b.v.get("play_new"))
        b.fold()
        a.send("pat", "仅信箱显示")
        self.wait(lambda: b.unread == 2)
        self.assertEqual(b.desktop.player.key, "pat")
        self.assertEqual(b.desktop.player.repeat, 1)
        self.assertFalse(b.isVisible())
        self.assertTrue(b.desktop.has_mail())
        a.send("flower")
        self.wait(lambda: b.unread == 3)
        self.assertNotEqual(b.desktop.player.key, "flower")
        b.desktop.rest()
        b.last_arrival = -10
        b.toggle_quiet()
        a.send("hug")
        self.wait(lambda: b.unread == 4)
        self.assertFalse(b.desktop.player.key)
        b.toggle_quiet()
        b.desktop.dragging = True
        b.play_arrival()
        self.assertFalse(b.desktop.player.key)
        b.desktop.dragging = False
        b.v.db.execute("UPDATE mail SET stamp=stamp-100000")
        b.play_arrival()
        self.assertFalse(b.desktop.player.key)
        self.assertEqual(b.v.count(b.link.room), 4)

    def test_brand_is_independent_of_cast(self):
        brand = QIcon(str(ASSETS / "branding" / "biduan-window.ico"))
        sizes = [16, 20, 24, 32, 40, 48, 64, 96, 128, 256]
        self.assertEqual(sorted(s.width() for s in brand.availableSizes()), sizes)
        h = self.h
        with patch.object(QSystemTrayIcon, "show"):
            h.install_tray()
        logo = h.findChild(QLabel, "brandLogo")
        for role in (1, 0):
            h.set_role(role)
            for icon in (self.app.windowIcon(), h.windowIcon(), h.tray.icon()):
                for size in (16, 40, 256):
                    pixels = QSize(size, size)
                    image = icon.pixmap(pixels, 1.0).toImage()
                    self.assertFalse(image.isNull())
                    self.assertEqual(image.pixelColor(0, 0).alpha(), 0)
                    self.assertEqual(image, brand.pixmap(pixels, 1.0).toImage())
            expected = brand.pixmap(logo.size(), logo.devicePixelRatioF())
            self.assertEqual(logo.pixmap().toImage(), expected.toImage())

    def test_rotation_and_custom_drag_by_role(self):
        h = self.h
        d = h.desktop
        for role, pools in enumerate((POOL, PINK)):
            h.set_role(role)
            for name, keys in pools.items():
                h.choose_status(name)
                if not keys:
                    self.assertEqual(role, 1)
                    self.assertIn(name, ("洗澡", "上厕所"))
                    self.assertFalse(d.last or d.player.key or d.idle.isActive())
                    self.assertEqual(d.pix.cacheKey(), neutral(role).cacheKey())
                    continue
                self.assertEqual(d.player.repeat, -1)
                self.assertTrue(d.player.timer.isActive())
                first = d.last
                self.assertIn(first, keys)
                d.idle_moment()
                self.assertEqual(d.last, first)
                for _ in range(2):
                    seen = set()
                    for _ in keys:
                        previous = d.last
                        self.assertEqual(d.last, d.player.key)
                        self.assertTrue(d.player.timer.isActive())
                        self.assertIn(d.last, keys)
                        seen.add(d.last)
                        d.rotate_at = 0
                        d.idle_moment()
                        if len(keys) > 1:
                            self.assertNotEqual(d.last, previous)
                    self.assertEqual(seen, set(keys))
            for seconds in (10, 30, 60, 300):
                h.set_interval(seconds)
                self.assertAlmostEqual(d.rotate_at - time.monotonic(), seconds, delta=1)
            h.library_key = "flower" if role else "pat"
            h.assign("拖动")
            before_drag = d.last
            QTest.mousePress(d, Qt.LeftButton, pos=QPoint(55, 55))
            QTest.mouseMove(d, QPoint(27, 24))
            self.assertEqual(d.player.key, h.library_key)
            QTest.mouseRelease(d, Qt.LeftButton, pos=QPoint(27, 24))
            self.assertFalse(d.dragging)
            self.assertEqual(d.status, "甜蜜")
            self.assertEqual(d.last, before_drag)

    def test_local_and_short_window(self):
        h = self.h
        h.resize(584, 450)
        self.app.processEvents()
        h.scrollers[0].verticalScrollBar().setValue(9999)
        QTest.qWait(100)
        self.shot(h, "short-view")
        self.assertGreater(h.scrollers[0].verticalScrollBar().maximum(), 0)
        self.assertTrue(h.send_btn.visibleRegion().boundingRect().height() >= 37)
        self.tap(h.send_btn)
        self.assertFalse(h.courier.base)
        self.assertFalse(h.link.state)
        self.assertFalse(h.v.rows(""))
        for i in range(5):
            h.step(i)
            QTest.qWait(30)
            self.assertEqual(h.scrollers[i].horizontalScrollBar().maximum(), 0)
        self.tap(h.nav[3])
        self.tap(h.casts[1])
        self.assertEqual(h.desktop.actor, 1)
        h.choose_status("洗澡")
        self.assertFalse(h.desktop.last)
        self.assertIn("暂无原片", h.status_btn.text())
        h.scale.setValue(64)
        self.assertEqual(h.desktop.width(), 64)
        h.scale.setValue(168)
        self.tap(h.toggle)
        h.set_interval(300)
        self.stop(h)
        h = self.make("a")
        self.assertTrue(h.quiet)
        self.assertEqual((h.who, h.desktop.width(), h.interval), (1, 168, 300))
        self.assertEqual(h.local_status, "洗澡")
        self.assertEqual(h.local_until, 0)
        h.tick()
        self.assertEqual(h.display(), "洗澡")
        h.change_timing(True)
        self.assertGreater(h.local_until, time.time() + 3500)
        h.local_until = time.time() - 1
        h.tick()
        self.assertFalse(h.display())

    def test_screens_and_scroll(self):
        h = self.h
        h.resize(584, 722)
        for index in range(5):
            h.step(index)
            QTest.qWait(70)
            if index == 3:
                # Show the normal installed preferences without enabling an internet request.
                h.updater.supported = True
                h.updater.message = "每天检查 GitHub，下载后退出时覆盖安装"
                h.render_updates()
                self.shot(h, "update-settings")
                h.updater.supported = False
                h.updater.message = "仅正式安装版可更新"
                h.render_updates()
            self.shot(h, f"screen{index}")
        h.resize(584, 420)
        self.tap(h.modes[1])
        self.tap(h.relay_edit)
        self.tap(h.consent)
        h.entry.setText("invalid")
        QTest.qWait(60)
        h.scrollers[4].verticalScrollBar().setValue(9999)
        self.app.processEvents()
        self.assertGreater(h.scrollers[4].verticalScrollBar().maximum(), 0)
        self.assertTrue(h.begin.isEnabled())
        self.assertEqual(
            h.begin.visibleRegion().boundingRect().height(), h.begin.height()
        )
        self.tap(h.begin)
        self.assertFalse(h.link.state)
        self.assertFalse(h.courier.base)
        self.tap(h.nav[1])
        h.set_category("拖动")
        self.assertIn("lift", h.keys)
        self.assertIn("pink-drag", h.keys)

    def test_missing_status_stays_neutral_until_overridden(self):
        h = self.h
        d = h.desktop
        h.library_key = "a13"
        h.set_role(1)
        h.wear_key()
        for name in ("洗澡", "上厕所"):
            h.choose_status("甜蜜")
            self.assertIn(d.player.key, PINK["甜蜜"])
            h.choose_status(name)
            self.assertIn((name + "  ·  暂无原片", name), h.status_choices())
            self.assertIn("暂无原片", h.status_btn.text())
            self.assertTrue(
                h.heading.geometry().right() < h.status_btn.geometry().left()
            )
            h.tick()
            self.assertFalse(d.player.key or d.last or d.idle.isActive())
            self.assertEqual(h.scenery.pix.cacheKey(), neutral(1).cacheKey())
            h.preview("hug")
            self.wait(lambda: not h.scenery.player.key and not d.player.key)
            self.assertEqual(h.scenery.pix.cacheKey(), neutral(1).cacheKey())
            self.assertEqual(d.pix.cacheKey(), neutral(1).cacheKey())
            h.toggle_quiet()
            h.hide_pet()
            h.show_pet()
            h.toggle_quiet()
            self.assertFalse(d.player.key)
            h.set_role(0)
            self.assertIn(d.last, POOL[name])
            h.set_role(1)
            self.assertEqual(d.pix.cacheKey(), neutral(1).cacheKey())
            h.library_key = "a13"
            h.assign(name)
            self.assertEqual(d.player.key, "a13")
            self.assertIn("自定义", h.status_btn.text())
            h.reset_override(name)
            self.assertFalse(d.player.key or d.player.timer.isActive())
            self.assertEqual(d.pix.cacheKey(), neutral(1).cacheKey())
        h.choose_status("")
        self.assertEqual(d.player.key, "a13")

    def test_status_album_matches_selected_actor(self):
        h = self.h
        h.step(1)
        for role, pools in enumerate((POOL, PINK)):
            h.set_role(role)
            for name, keys in pools.items():
                h.set_category(name)
                self.assertEqual(h.keys, keys)
                self.assertIn(ROLE[role], h.found.text())
                self.assertEqual(h.empty.isVisible(), not keys)
                self.assertEqual(h.shuffle.isEnabled(), bool(keys))
                h.term.setText(name)
                self.assertEqual(h.keys, keys)
        h.set_category("工作")
        h.browse(h.keys[0])
        self.assertIn(h.library_key, STATUS_CLIPS)
        self.assertFalse(h.pick.isEnabled())
        self.assertTrue(h.available(h.library_key))
        self.assertEqual(h.desktop.player.key, h.library_key)
        selected = h.selected
        h.use_item()
        self.assertEqual(h.selected, selected)
        h.set_role(0)
        self.assertEqual(h.keys, POOL["工作"])
        h.term.setText("洗澡")
        h.set_role(1)
        self.assertFalse(h.keys)
        self.assertIn("暂无", h.empty.text())
        h.set_category("全部原片")
        self.assertEqual(h.keys, list(CLIPS))

    def test_rotation_choices_survive_restart_and_do_not_affect_other_roles(self):
        h = self.h
        h.choose_status("吃饭")
        self.tap(h.edit_rotation)
        self.assertEqual(h.rotation_name, "吃饭")
        original_key = h.desktop.last
        other = next(k for k in POOL["吃饭"] if k != original_key)
        self.tap(h.rotation_checks[original_key])
        self.assertEqual(h.desktop.player.key, other)
        self.assertEqual(h.status_pool("吃饭"), [other])
        self.assertIn("1/2", h.found.text())
        h.set_role(1)
        self.assertEqual(h.status_pool("吃饭"), PINK["吃饭"])
        h.set_role(0)
        self.assertFalse(h.rotation_checks[original_key].isChecked())
        self.tap(h.rotation_checks[other])
        self.assertFalse(h.status_pool("吃饭"))
        self.assertFalse(h.desktop.player.key)
        self.assertEqual(h.desktop.pix.cacheKey(), neutral(0).cacheKey())
        self.assertIn("已停用", h.status_btn.text())
        self.assertIn(("吃饭  ·  已停用", "吃饭"), h.status_choices())
        self.stop(h)
        h = self.make("a")
        self.assertEqual(h.display(), "吃饭")
        self.assertFalse(h.desktop.player.key)
        self.tap(h.edit_rotation)
        self.assertEqual(h.rotation_name, "吃饭")
        self.assertTrue(h.restore_rotation.isVisible())
        self.tap(h.restore_rotation)
        self.assertEqual(h.status_pool("吃饭"), POOL["吃饭"])
        self.assertIn(h.desktop.player.key, POOL["吃饭"])
        self.assertFalse(h.restore_rotation.isVisible())
        h.library_key = "flower"
        h.assign("吃饭")
        self.tap(h.rotation_checks[original_key])
        self.assertEqual(h.desktop.player.key, "flower")
        self.tap(h.restore_rotation)
        self.assertIn(h.desktop.player.key, POOL["吃饭"])
        self.assertEqual(h.status_pool("吃饭"), POOL["吃饭"])

    def test_status_previews_stop_in_background(self):
        h = self.h
        h.set_role(1)
        h.choose_status("工作")
        self.tap(h.edit_rotation)
        name = PINK["工作"][0]
        movie = h.rotation_movies[name]
        self.assertEqual(movie.state(), QMovie.Running)
        before = movie.currentFrameNumber()
        self.wait(lambda: movie.currentFrameNumber() != before)
        h.fold()
        self.assertEqual(movie.state(), QMovie.NotRunning)
        self.assertTrue(h.desktop.player.timer.isActive())
        h.show()
        self.assertEqual(movie.state(), QMovie.Running)
        h.step(0)
        self.assertEqual(movie.state(), QMovie.NotRunning)
        h.step(1)
        h.toggle_quiet()
        self.assertEqual(movie.state(), QMovie.NotRunning)
        self.assertFalse(h.desktop.player.timer.isActive())
        h.toggle_quiet()
        self.assertEqual(movie.state(), QMovie.Running)
        self.assertTrue(h.desktop.player.timer.isActive())
        self.tap(h.rotation_checks[name])
        self.assertEqual(h.desktop.pix.cacheKey(), neutral(1).cacheKey())
        self.tap(h.rotation_checks[name])
        self.assertEqual(h.desktop.player.key, name)
        self.assertEqual(h.desktop.player.repeat, -1)

    def test_album_and_import(self):
        h = self.h
        self.tap(h.nav[1])
        self.tap(h.all_clips)
        QTest.qWait(90)
        self.assertEqual(len(h.keys), 520)
        self.assertEqual(h.page_count.maximum(), 21)
        h.page_count.setValue(19)
        self.assertEqual(h.page_index, 18)
        self.tap(h.next_page)
        self.assertEqual(h.page_count.value(), 20)
        self.tap(h.stars_shortcut)
        self.assertIn("hug", h.keys)
        self.tap(h.all_clips)
        self.assertGreater(h.book.verticalScrollBar().maximum(), 0)
        h.term.setText("不存在的动作")
        self.assertFalse(h.pick.isVisible())
        h.term.setText("抱抱")
        self.assertIn("hug", h.keys)
        h.browse("hug")
        self.tap(h.star)
        self.assertNotIn("hug", h.favorites)
        self.tap(h.pick)
        self.assertFalse(h.link.state)
        h.choose("a13")
        self.assertEqual(h.scenery.current, "a13")
        self.assertNotIn(h.selected, h.tiles)
        self.assertEqual(h.load_local([str(original("letter"))]), 1)
        self.tap(h.nav[1])
        h.set_category("本机导入")
        self.assertEqual(len(h.keys), 1)
        self.assertFalse(h.pick.isEnabled())
        h.assign("吃饭")
        self.assertEqual(h.status_pool("吃饭"), [h.library_key])
        h.set_role(1)
        self.assertEqual(h.status_pool("吃饭"), PINK["吃饭"])
        h.set_role(0)
        h.reset_override("吃饭")
        self.assertEqual(h.status_pool("吃饭"), POOL["吃饭"])
        h.wear_key()
        self.assertTrue(h.idle_key().startswith("custom-"))
        h.desktop.hide()
        self.assertFalse(h.desktop.player.timer.isActive() or h.desktop.idle.isActive())

    def test_incremental_import_deduplicates_and_stays_local(self):
        h = self.h
        self.tap(h.nav[1])
        h.copy_gifs([original("letter")] * 101)
        self.assertFalse(h.copy_timer.isActive())
        h.copy_gifs(
            [
                original("letter"),
                original("letter"),
                original("hug"),
                h.base / "gone.gif",
            ]
        )
        self.assertTrue(h.copy_timer.isActive())
        self.assertFalse(h.import_btn.isEnabled())
        self.wait(lambda: not h.copy_timer.isActive())
        self.assertEqual(h.import_count, 2)
        self.assertEqual(h.folder, "本机导入")
        self.assertEqual(len(h.keys), 2)
        self.assertTrue(h.import_btn.isEnabled())
        self.assertFalse(h.pick.isEnabled())
        h.wear_key()
        key = h.library_key
        self.stop(h)
        h = self.make("a")
        self.assertEqual(len(h.local_files), 2)
        self.assertEqual(h.idle_key(), key)
        self.assertEqual(h.desktop.player.key, key)
        self.assertEqual(h.desktop.player.repeat, -1)
        self.assertFalse(h.link.state or h.courier.base)

    def test_drag_tap_no_unwanted_send(self):
        h = self.h
        h.fold()
        d = h.desktop
        for role, drag in [(0, "lift"), (1, "pink-drag")]:
            h.set_role(role)
            QTest.mousePress(d, Qt.LeftButton, pos=QPoint(55, 55))
            QTest.mouseMove(d, QPoint(35, 25))
            QTest.qWait(70)
            self.assertTrue(d.dragging)
            self.assertEqual(d.player.key, drag)
            self.shot(d, "drag-" + str(role))
            QTest.mouseRelease(d, Qt.LeftButton, pos=QPoint(35, 25))
            self.assertFalse(d.dragging)
            self.assertFalse(h.v.rows(""))
        QTest.mouseDClick(d, Qt.LeftButton, pos=QPoint(44, 55))
        self.assertTrue(h.isVisible())
        h.hide_pet()
        self.assertFalse(h.desktop.isVisible())
        self.assertFalse(h.desktop.player.timer.isActive())

    def test_hover_quiet_taps_and_follow(self):
        h, d = self.h, self.h.desktop
        for role in (0, 1):
            h.set_role(role)
            d.rest()
            d.peek_after = 0
            d.peek()
            self.assertEqual(d.player.key, "a10" if role else "blink")
            d.rest()
            d.peek()
            self.assertFalse(d.player.key)
            for y in (22, 79):
                last = d.last_tap
                QTest.mouseClick(d, Qt.LeftButton, pos=QPoint(50, y))
                d.single.stop()
                d.tapped()
                self.assertNotEqual(d.last_tap, last)
                self.assertEqual(d.head_hit, y == 22)
                self.assertEqual(d.player.key, d.last_tap)
                self.assertEqual(CLIPS[d.last_tap]["cast"], ("小福猩", "小粉猩")[role])
            h.toggle_quiet()
            d.peek_after = 0
            d.peek()
            self.assertFalse(d.player.key)
            h.toggle_quiet()
            h.choose_status("工作")
            before = d.player.key
            d.peek()
            self.assertEqual(d.player.key, before)
            h.choose_status("")

    def test_frames(self):
        self.assertEqual(set(PINK), set(POOL))
        frames = 0
        for key, data in MEDIA.items():
            with self.subTest(key=key):
                self.assertFalse(poster(key).isNull())
                seq = sequence(key)
                self.assertEqual(len(seq), data["frames"])
                self.assertTrue(all(ms > 0 and not p.isNull() for p, ms in seq))
                if key in CLIPS:
                    frames += len(seq)
        self.assertEqual(frames, 9995)

    def test_folder_index_search_paging_and_favorites(self):
        h = self.h
        self.tap(h.nav[1])
        h.change_folders([original("hug").parent])
        self.wait(lambda: not h.scan_timer.isActive())
        self.assertEqual(len(h.external), 520)
        self.assertFalse((h.base / "own").exists())
        self.assertEqual(len(h.gallery), 25)
        self.assertFalse(h.pick.isEnabled())
        h.page_to(15)
        QTest.qWait(70)
        self.assertEqual(h.page_index, 15)
        h.book.verticalScrollBar().setValue(9999)
        before = h.book.verticalScrollBar().value()
        self.tap(h.star)
        self.assertEqual(h.page_index, 15)
        self.assertEqual(h.book.verticalScrollBar().value(), before)
        h.term.setText("给你的信_4886")
        self.assertIn("v10585", h.keys)
        h.term.setText("安慰打气")
        self.assertIn("v1095", h.keys)
        h.term.setText("V10585")
        self.assertTrue(any(k in h.external for k in h.keys))
        custom = next(k for k in h.keys if k in h.external)
        h.browse(custom)
        self.assertEqual(h.desktop.player.key, custom)
        h.assign("工作")
        h.choose_status("工作")
        self.assertEqual(h.desktop.last, custom)
        h.change_folders([h.base / "missing"])
        self.wait(lambda: not h.scan_timer.isActive())
        self.assertIn(h.desktop.last, POOL["工作"])
        self.assertFalse(h.external)
        self.assertTrue(original("v10585").is_file())
        h.set_category("全部原片")
        h.page_to(20)
        self.assertEqual(len(h.gallery), 20)
        self.assertFalse(h.next_page.isEnabled())
        self.shot(h, "shelf")

    def test_edit_idle_does_not_notify_or_clear_status(self):
        a, b = self.pair()
        self.tap(a.switch)
        self.tap(a.sharing)
        a.choose_status("工作")
        self.wait(lambda: b.link.state["remote"] == "工作")
        rev = a.link.state["status_rev"]
        a.library_key = "v1054"
        a.wear_key()
        self.assertEqual(a.display(), "工作")
        self.assertEqual(a.link.state["status_rev"], rev)
        a.choose_status("")
        self.assertEqual(a.desktop.player.key, "v1054")
        self.wait(lambda: not b.link.state["remote"])

    def test_playback_continues_and_recovers(self):
        h = self.h
        d = h.desktop
        h.choose_status("工作")
        h.choose_status("开心")
        h.choose_status("睡觉")
        h.tick()
        self.assertEqual(d.status, "睡觉")
        key = d.last
        self.assertEqual(d.player.repeat, -1)
        QTest.qWait(2600)
        self.assertTrue(d.player.timer.isActive())
        self.assertEqual(d.player.key, key)
        self.assertEqual(d.pix.cacheKey(), h.scenery.pix.cacheKey())
        d.player.timer.stop()
        h.tick()
        self.assertTrue(d.player.timer.isActive())
        self.assertEqual(d.player.key, key)
        d.player.stop()
        h.tick()
        self.assertEqual(d.player.key, key)
        d.play("hug", once=True)
        self.wait(lambda: d.player.key == key)
        h.toggle_quiet()
        h.tick()
        self.assertFalse(d.player.timer.isActive() or d.idle.isActive())
        h.toggle_quiet()
        self.assertEqual(d.player.key, key)
        h.hide_pet()
        h.tick()
        self.assertFalse(d.player.timer.isActive())
        h.show_pet()
        self.assertEqual(d.player.key, key)
        seen = {key}
        for _ in range(len(POOL["睡觉"]) - 1):
            d.rotate_at = 0
            d.idle_moment()
            seen.add(d.last)
        self.assertEqual(seen, set(POOL["睡觉"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
