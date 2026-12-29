"""BiDuan Window Seat - Windows desktop companion."""

import ctypes
import hashlib
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

from album import Album
from app_version import VERSION
from bond import MAX_CHARS, Link
from controls import Header, action_menu, button, label, layout, rule, strip, tile
from courier import Courier
from desktop import Desktop, work_area
from letters import Mailbox
from local_media import LocalMedia
from motion import (
    ASSETS,
    CLIPS,
    COMMON,
    IDLE,
    INK,
    LABELS,
    MUTED,
    PINK,
    POOL,
    ROLE,
    ROOT,
    ROSE,
    WindowView,
    icon,
    poster,
)
from nacl.exceptions import CryptoError
from pairing import PairPage
from preferences import Preferences
from PySide6.QtCore import QEvent, QLockFile, QPoint, QSize, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QMenu,
    QMessageBox,
    QScrollArea,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)
from updates import Updater
from vault import Vault


class Home(QWidget, Album, Preferences, Mailbox, PairPage, LocalMedia):
    def __init__(self, path, with_tray=True, local_test=False, probe=False):
        super().__init__(
            None, Qt.Window | Qt.FramelessWindowHint | Qt.WindowMinimizeButtonHint
        )
        self.setWindowTitle("彼端 · 窗边")
        self.setWindowIcon(QApplication.windowIcon())
        self.local_test = local_test
        self.base = Path(path)
        self.v = Vault(self.base / "window.db")
        self.loading = True
        self.quitting = False
        self.link = Link(self.v, CLIPS, POOL)
        self.courier = Courier(self.link, self)
        if self.link.state and self.v.get("paused", False):
            self.courier.pause(True)
        self.updater = Updater(self)
        self.who = self.v.get("role", 0)
        self.skipped = self.v.get("skipped_status_clips", {})
        self.interval = self.v.get("interval", 60)
        self.quiet = self.v.get("quiet", False)
        self.unread = 0
        self.last_arrival = -10.0
        self.follow = False
        self.shared = False
        self.bound = None
        self.local_status, self.local_until = self.v.get("mine", ["", 0])
        self.timed_status = self.v.get("timed_status", False)
        if self.local_until and self.local_until <= time.time():
            self.local_status, self.local_until = "", 0
        self.selected = "hug"
        self.library_key = "hug"
        self.folder = "精选"
        self.favorites = set(self.v.get("stars", COMMON))
        self.init_local()
        self.setObjectName("shell")
        self.setFixedWidth(584)
        self.setMinimumHeight(412)
        self.setAttribute(Qt.WA_StyledBackground)
        area = QApplication.primaryScreen().availableGeometry()
        self.resize(584, min(722, max(412, area.height() - 48)))
        self.move(area.center() - self.rect().center())
        self.root = layout(self, pad=(1, 1, 1, 1))
        self.top()
        self.tabs = QStackedWidget()
        self.root.addWidget(self.tabs, 1)
        self.scrollers = []
        self.pages = []
        self.desktop = Desktop(self)
        self.home_page()
        self.library_page()
        self.mail_page()
        self.preferences_page()
        self.pair_page()
        self.navigation()
        self.banner = label("", "banner")
        self.banner.setParent(self)
        self.banner.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.banner.hide()
        self.hide_banner = QTimer(self)
        self.hide_banner.setSingleShot(True)
        self.hide_banner.timeout.connect(self.banner.hide)
        self.tray = None
        if with_tray and QSystemTrayIcon.isSystemTrayAvailable():
            self.install_tray()
        self.updater.changed.connect(self.render_updates)
        self.render_updates()
        self.escape = QShortcut(QKeySequence(Qt.Key_Escape), self)
        self.escape.activated.connect(self.back)
        self.desktop.set_size(self.scale.value())
        self.desktop.setWindowFlag(Qt.WindowStaysOnTopHint, self.on_top.isChecked())
        pos = self.v.get("position", [])
        if pos:
            self.desktop.constrain(QPoint(*pos))
        else:
            self.locate()
        if not probe and (not self.v.get("hidden", False) or self.tray is None):
            self.desktop.show()
        else:
            self.desktop.hide()
        self.courier.changed.connect(self.changed)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000)
        self.loading = False
        self.step(0)
        self.changed()
        if self.roots and not probe:
            self.start_scan()
        if (
            not self.quiet
            and not self.follow
            and not self.display()
            and not self.idle_key()
        ):
            self.desktop.play("wave" if self.who else "hello")

    def store(self, name, value):
        with self.v.write():
            self.v.put(name, value)

    def install_tray(self):
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.tray_menu = QMenu(self)
        actions = self.tray_menu
        actions.addAction(icon("house"), "打开小窝", lambda: self.open_page(0))
        actions.addAction(icon("mail"), "打开信箱", self.open_received)
        actions.addAction(icon("eye"), "找回桌宠", self.locate)
        self.tray_visible = actions.addAction(
            icon("eye-off"), "隐藏桌宠", self.toggle_visible
        )
        self.tray_quiet = actions.addAction(icon("moon"), "安静陪伴", self.toggle_quiet)
        states = actions.addMenu(icon("clock"), "我的近况")
        for title, key in self.status_choices():
            act = states.addAction(title)
            act.triggered.connect(lambda _=False, k=key: self.choose_status(k))
        states.aboutToShow.connect(lambda: self.refresh_status_actions(states))
        actions.addSeparator()
        actions.addAction(icon("link"), "两个人", lambda: self.open_page(4))
        self.tray_update = actions.addAction(
            icon("refresh-cw"), "检查更新", self.tray_updates
        )
        actions.addAction(icon("power"), "退出彼端", self.shutdown)
        self.tray.setContextMenu(actions)
        self.tray.activated.connect(self.tray_activated)
        self.tray.show()

    def tray_activated(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self.open_page(0)

    def tray_updates(self):
        self.open_page(3)
        self.scrollers[3].ensureWidgetVisible(self.update_action)
        if not self.updater.busy and not self.updater.ready:
            self.updater.check()

    def back(self):
        if self.tabs.currentIndex() == 2 and self.detail:
            self.list_mail()
        elif self.tabs.currentIndex() != 0:
            self.step(0)
        else:
            self.fold()

    def locate(self):
        pos = self.geometry().bottomRight() + QPoint(28, -self.desktop.edge - 24)
        if pos.x() + self.desktop.width() > work_area(self.geometry().center()).right():
            pos.setX(self.geometry().left() - self.desktop.width() - 22)
        self.desktop.constrain(pos)
        self.remember_pos()
        if not self.loading:
            self.show_pet()

    def remember_pos(self):
        self.store("position", [self.desktop.x(), self.desktop.y()])

    def toggle_visible(self):
        self.hide_pet() if self.desktop.isVisible() else self.show_pet()

    def hide_pet(self):
        self.desktop.hide()
        self.store("hidden", True)
        self.refresh()

    def show_pet(self):
        if not self.desktop.isVisible():
            self.desktop.show()
            self.store("hidden", False)
        self.refresh()

    def top(self):
        bar = Header()
        h = layout(bar, QHBoxLayout, 6, (15, 6, 9, 6))
        bar.setFixedHeight(58)
        logo = label()
        logo.setObjectName("brandLogo")
        logo.setFixedSize(40, 40)
        logo.setAlignment(Qt.AlignCenter)
        logo.setPixmap(self.windowIcon().pixmap(logo.size(), self.devicePixelRatioF()))
        h.addWidget(logo)
        h.addWidget(label("彼端", "brand"))
        h.addWidget(label("窗边", "demo"))
        h.addStretch()
        self.switch = button(
            "", lambda: self.step(4), "link", "light", "管理两个人的连接"
        )
        self.switch.setMaximumWidth(185)
        h.addWidget(self.switch)
        self.silence = button("", self.toggle_quiet, "moon", "mini", "安静陪伴")
        self.silence.setFixedSize(32, 32)
        h.addWidget(self.silence)
        self.fold_btn = button("", self.fold, "minus", "mini", "只留桌宠，双击它可回来")
        self.fold_btn.setFixedSize(30, 32)
        h.addWidget(self.fold_btn)
        self.quit_btn = button("", self.close, "x", "close", "关闭小窝，保留桌面陪伴")
        self.quit_btn.setFixedSize(30, 32)
        h.addWidget(self.quit_btn)
        self.root.addWidget(bar)

    def page(self, margin=True):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.NoFrame)
        view = QWidget()
        view.setObjectName("page")
        view.setAttribute(Qt.WA_StyledBackground)
        scroll.setWidget(view)
        self.tabs.addWidget(scroll)
        self.scrollers.append(scroll)
        self.pages.append(view)
        return layout(
            view,
            space=14 if margin else 0,
            pad=(23, 16, 23, 18) if margin else (0, 0, 0, 0),
        )

    def navigation(self):
        rule(self.root)
        h = strip(self.root, 5)
        h.setContentsMargins(15, 9, 15, 10)
        self.nav = []
        for i, (name, glyph) in enumerate(
            [
                ("小窝", "house"),
                ("动作册", "clapperboard"),
                ("信箱", "mail"),
                ("偏好", "settings"),
            ]
        ):
            btn = button(" " + name, lambda x=i: self.step(x), glyph, "nav")
            btn.setCheckable(True)
            btn.setFixedHeight(42)
            self.nav.append(btn)
            h.addWidget(btn, 1)
        self.tabs.currentChanged.connect(self.update_tabs)

    def update_tabs(self, index):
        self.sync_previews()
        for i, b in enumerate(self.nav):
            b.setChecked(i == index)
            b.setIcon(
                icon(
                    ("house", "clapperboard", "mail", "settings")[i],
                    ROSE if i == index else MUTED,
                )
            )

    def step(self, index):
        if index != 4 and self.invite_view.isVisible():
            self.reveal()
        self.banner.hide()
        self.letter_player.stop()
        self.tabs.setCurrentIndex(index)
        self.update_tabs(index)
        self.scenery.player.stop()
        self.scenery.rest()
        if index == 2:
            self.select_archive("")
        if index == 1 and self.folder == "最近使用":
            self.filter_items()
        if index == 4:
            self.update_pair()
        if index == 3:
            self.update_prefs()
        self.scrollers[index].verticalScrollBar().setValue(0)

    def home_page(self):
        body = self.page(False)
        self.scenery = WindowView(self.pages[0])
        self.scenery.setFixedHeight(252)
        body.addWidget(self.scenery)
        footer = QVBoxLayout()
        footer.setContentsMargins(24, 16, 24, 16)
        footer.setSpacing(11)
        body.addLayout(footer)
        row = strip(footer)
        self.heading = label("", "title")
        row.addWidget(self.heading)
        row.addStretch()
        self.edit_rotation = button(
            "", self.edit_my_rotation, "shuffle", "mini", "调整我的近况动作"
        )
        self.edit_rotation.setFixedSize(32, 32)
        row.addWidget(self.edit_rotation)
        self.status_btn = button(
            "", self.status_menu, "chevron-down", "field", "只设置自己主动分享的近况"
        )
        self.status_btn.setLayoutDirection(Qt.RightToLeft)
        row.addWidget(self.status_btn)
        self.tiles = {}
        line = strip(footer, 9)
        for i, key in enumerate(COMMON):
            item = tile(key, i, self.choose, 62)
            line.addWidget(item, 1)
            self.tiles[key] = item
        self.draft = QLineEdit()
        self.draft.setMaxLength(4096)
        self.draft.setPlaceholderText("捎句话给对方（选填）")
        self.draft.setAccessibleName("附言")
        self.draft.setFixedHeight(43)
        self.draft.setClearButtonEnabled(True)
        self.draft.textChanged.connect(self.save_draft)
        footer.addWidget(self.draft)
        self.own_row = QWidget()
        row = layout(self.own_row, QHBoxLayout, 7)
        row.addWidget(label("我的桌宠", "description"))
        row.addStretch()
        self.local_cast = []
        for i, k in enumerate(IDLE):
            btn = button(" " + ROLE[i], lambda n=i: self.set_role(n), style="cast")
            btn.setCheckable(True)
            btn.setIcon(QIcon(poster(k)))
            btn.setIconSize(QSize(33, 33))
            btn.setFixedHeight(43)
            row.addWidget(btn)
            self.local_cast.append(btn)
        footer.addWidget(self.own_row)
        bottom = strip(footer)
        self.more = button(" 更多动作", lambda: self.step(1), "images", "light")
        bottom.addWidget(self.more)
        bottom.addStretch()
        self.send_btn = button(
            "", self.send_selected, "send", "primary", "送出心意", "#ffffff"
        )
        self.send_btn.setMinimumWidth(184)
        bottom.addWidget(self.send_btn)
        footer.addSpacing(2)
        rule(footer)
        mailrow = strip(footer)
        self.mail_hint = label("", "description")
        mailrow.addWidget(self.mail_hint)
        mailrow.addStretch()
        self.go = button("", self.go_next, "arrow-right", "link", "", ROSE)
        self.go.setLayoutDirection(Qt.RightToLeft)
        mailrow.addWidget(self.go)
        body.addStretch()

    def stop_scan(self):
        self.scan_cancel.set()
        self.scan_timer.stop()
        self.copy_timer.stop()

    def default_pools(self):
        return PINK if self.who else POOL

    def rotation_pool(self, name):
        excluded = self.skipped.get(ROLE[self.who], {}).get(name, [])
        return [k for k in self.default_pools()[name] if k not in excluded]

    def status_pool(self, key):
        custom = self.overrides().get(key)
        return [custom] if custom else self.rotation_pool(key)

    def status_note(self, name, overrides):
        if name in overrides:
            return "自定义"
        if not self.default_pools()[name]:
            return "暂无原片"
        if not self.rotation_pool(name):
            return "已停用"
        return ""

    def display_actor(self):
        return self.who

    def display(self):
        if self.follow:
            if not self.link.paired or self.courier.paused or not self.courier.online:
                return ""
            return (
                self.link.state["remote"]
                if self.link.state["remote_until"] > time.time()
                else ""
            )
        return (
            self.local_status
            if not self.local_until or self.local_until > time.time()
            else ""
        )

    def status_choices(self):
        overrides = self.overrides()
        choices = [("结束近况", "")]
        for name in POOL:
            note = self.status_note(name, overrides)
            title = name + ("  ·  " + note if note else "")
            choices.append((title, name))
        return choices

    def refresh_status_actions(self, menu):
        for action, (title, _) in zip(menu.actions(), self.status_choices()):
            action.setText(title)

    def status_menu(self):
        action_menu(self.status_btn, self.status_choices(), self.choose_status)

    def choose_status(self, key):
        self.local_status = key
        share_until = int(time.time()) + 3600 if key else 0
        self.local_until = share_until if self.timed_status else 0
        self.store("mine", [key, self.local_until])
        sync = self.link.paired and self.shared
        if sync:
            self.link.share(key, share_until)
        self.desktop.rest()
        if self.tabs.currentIndex() == 0:
            self.scenery.player.stop()
            self.scenery.rest()
        self.refresh()
        msg = (
            "分享 1 小时"
            if sync
            else "仅本机，1 小时后结束"
            if self.timed_status
            else "仅本机，持续至手动结束"
        )
        if not key:
            msg = "近况已结束"
        elif self.follow:
            msg += " · 桌面正跟随对方"
        elif not self.status_pool(key):
            note = self.status_note(key, self.overrides())
            msg = f"{ROLE[self.who]} · {key}{note}，保持静止"
            if sync:
                msg += " · 分享 1 小时"
        elif self.quiet:
            msg += " · 安静陪伴已暂停动画"
        elif not self.desktop.isVisible():
            msg += " · 桌宠已隐藏"
        self.toast(msg)

    def choose(self, key):
        self.selected = key
        self.remember_clip(key)
        self.scenery.current = "together" if key in COMMON else key
        self.update_selection()
        self.preview(key)

    def preview(self, key):
        if self.isVisible() and self.tabs.currentIndex() == 0:
            self.scenery.player.play(key)
        self.desktop.play(key)

    def save_draft(self, text):
        if self.link.paired and not self.loading:
            self.store("caption:" + self.link.room, text)
        if hasattr(self, "send_btn"):
            self.update_selection()

    def update_selection(self):
        for k, b in self.tiles.items():
            b.setChecked(k == self.selected)
        too_long = len(self.draft.text()) > MAX_CHARS
        caption = ("送出" if self.link.paired else "播放") + LABELS[self.selected]
        self.send_btn.setText(" " + ("附言上限 420 字" if too_long else caption))
        self.send_btn.setIcon(icon("send" if self.link.paired else "play", "#ffffff"))
        self.send_btn.setAccessibleName(caption)
        self.send_btn.setEnabled(not too_long)
        self.send_btn.setToolTip(
            "发送给已配对的另一半" if self.link.paired else "仅在本机播放"
        )

    def send_selected(self):
        if not self.link.paired:
            self.preview(self.selected)
            return
        if self.send(self.selected, self.draft.text()):
            self.draft.clear()

    def send(self, key, body="", parent=""):
        try:
            self.link.send(key, body, parent)
        except ValueError as exc:
            self.toast(str(exc))
            return False
        if key:
            self.remember_clip(key)
            self.preview(key)
        if parent:
            self.list_mail()
        self.changed()
        self.toast(
            "信已存好，联网后会自动投递"
            if not self.courier.online
            else "已存到发件箱，正在投递"
        )
        return True

    def go_next(self):
        if not self.link.paired:
            self.step(4)
        else:
            self.open_received()

    def tick(self):
        if self.quitting:
            return
        self.link.expire()
        if self.link.events:
            self.changed()
        if self.local_status and self.local_until and self.local_until <= time.time():
            self.local_status = ""
            self.local_until = 0
            self.store("mine", ["", 0])
            self.refresh()
        self.desktop.ensure_playing()
        if self.isVisible():
            if (
                self.tabs.currentIndex() == 4
                and self.link.state
                and not self.link.paired
            ):
                self.update_pair()
            self.update_status()

    def changed(self):
        if self.loading or self.quitting:
            return
        events = self.link.take_events()
        self.courier.bind()
        room = self.link.room if self.link.paired else ""
        if self.bound != room:
            self.loading = True
            self.bound = room
            self.shared = self.v.get("shared:" + room, False) if room else False
            self.follow = self.v.get("follow:" + room, False) if room else False
            self.draft.setText(self.v.get("caption:" + room, "") if room else "")
            self.box.setPlainText(self.v.get("draft:" + room, "") if room else "")
            self.loading = False
            self.draft_note()
            self.select_archive("")
            self.desktop.rest()
            if "link" in events and room:
                self.step(0)
                if not self.quiet:
                    self.preview("hug")
                self.toast("配对成功，现在可以送出心意了")
        if "remote_end" in events:
            self.toast("对方已解除配对，历史信件留在本机")
        elif "expired" in events:
            self.toast("邀请已过期，请重新生成")
        if self.display() != self.desktop.status:
            self.desktop.rest()
        if events.intersection({"mail", "incoming"}) and self.tabs.currentIndex() == 2:
            if not self.detail and not self.archive:
                self.list_mail()
            elif self.detail and self.detail["outgoing"] and not self.archive:
                from letters import DELIVERY

                new = self.v.letter(self.link.room, self.detail["ident"])
                if new:
                    self.mail_note.setText(
                        self.mail_note.text().split("·")[0]
                        + "·   "
                        + DELIVERY[new["state"]]
                    )
        self.refresh()
        if "incoming" in events and not self.quiet and self.desktop.isVisible():
            self.toast("收到一封新来信")
            self.play_arrival()

    def play_arrival(self):
        if (
            not self.play_new.isChecked()
            or self.quiet
            or self.desktop.dragging
            or self.desktop.press is not None
            or not self.desktop.isVisible()
            or time.monotonic() - self.last_arrival < 5
        ):
            return
        rows = self.v.rows(self.link.room, limit=1)
        if not rows:
            return
        new = rows[0]
        if (
            not new["outgoing"]
            and not new["opened"]
            and new["gesture"] in CLIPS
            and abs(time.time() - new["stamp"] / 1000) <= 90
        ):
            self.last_arrival = time.monotonic()
            self.desktop.play(new["gesture"], once=True)

    def update_status(self):
        self.edit_rotation.setVisible(bool(self.local_status))
        label = "我的近况 · " + self.local_status if self.local_status else "选个近况"
        overrides = self.overrides()
        if self.local_status:
            note = self.status_note(self.local_status, overrides)
            if note:
                label += f"（{note}）"
        self.status_btn.setText(label + "  ")
        self.status_btn.setAccessibleName(label)
        if self.follow:
            msg = (
                "对方已分享，桌面以动作呈现"
                if self.display()
                else "尚无有效的对方近况，桌面保持待机"
            )
        elif not self.local_status:
            msg = "近况仅在本机显示" if not self.shared else "选择近况后将分享 1 小时"
        elif not self.local_until:
            msg = "本机近况持续到手动结束" + (
                "，对外分享最长 1 小时" if self.shared else ""
            )
        else:
            left = max(1, int((self.local_until - time.time() + 59) / 60))
            msg = f"我的近况将在 {left} 分钟后结束"
        status = self.display()
        if status and status not in overrides and not self.rotation_pool(status):
            note = self.status_note(status, overrides)
            msg = f"{ROLE[self.who]} · {note}，保持静止"
        elif self.quiet:
            msg = "安静陪伴已暂停自动播放"
        elif status in overrides:
            msg = f"{ROLE[self.who]}正在使用自定义动作"
        self.follow_note.setText(msg)
        self.status_btn.setToolTip(msg)

    def refresh(self):
        paired = self.link.paired
        self.unread = self.v.count(self.link.room) if paired else 0
        self.desktop.update()
        self.draft.setVisible(paired)
        self.own_row.setVisible(not paired)
        for i, b in enumerate(self.local_cast):
            b.setChecked(i == self.who)
        self.switch.setText(
            "  "
            + ("两个人" if paired else ("配对中" if self.link.state else "邀请另一半"))
        )
        self.switch.setAccessibleName(self.switch.text().strip())
        self.switch.setIcon(icon("link", ROSE if paired else INK))
        self.heading.setText("给对方一点心意" if paired else "窗边小窝")
        self.silence.setIcon(
            icon("bell-off" if self.quiet else "moon", ROSE if self.quiet else INK)
        )
        self.silence.setToolTip("结束安静" if self.quiet else "安静陪伴")
        self.nav[2].setText(
            " 信箱" + (f" · {min(99, self.unread)}" if self.unread else "")
        )
        note = self.courier.failure or self.courier.note
        if paired:
            note = (
                note
                + "   ·   "
                + (f"{self.unread} 封未拆来信" if self.unread else "暂无新来信")
            )
        elif not self.link.state:
            note = "本机陪伴   ·   " + str(len(CLIPS)) + " 段原片"
        self.mail_hint.setText(note)
        self.go.setText(
            ("打开来信" if self.unread else "写张纸条") + "  "
            if paired
            else ("查看配对  " if self.link.state else "两个人  ")
        )
        self.go.setAccessibleName(self.go.text().strip())
        self.update_status()
        self.update_prefs()
        self.update_pair()
        self.update_selection()
        if self.tray:
            self.tray_visible.setText(
                "隐藏桌宠" if self.desktop.isVisible() else "显示桌宠"
            )
            self.tray_quiet.setText("结束安静" if self.quiet else "安静陪伴")
            self.tray.setToolTip(
                "彼端 · 窗边"
                + (
                    "   有新来信"
                    if self.unread and not self.quiet and self.desktop.isVisible()
                    else ""
                )
            )

    def toast(self, text):
        if not self.isVisible():
            return
        self.banner.setText(text[:38])
        self.banner.adjustSize()
        self.banner.move((self.width() - self.banner.width()) // 2, 60)
        self.banner.raise_()
        self.banner.show()
        self.hide_banner.start(2050)

    def fold(self):
        if self.invite_view.isVisible():
            self.reveal()
        self.letter_player.stop()
        self.scenery.player.stop()
        self.scenery.rest()
        self.banner.hide()
        if self.tabs.currentIndex() == 2:
            self.list_mail()
        if not self.tray and not self.desktop.isVisible():
            self.show_pet()
        self.hide()

    def showEvent(self, event):
        super().showEvent(event)
        self.sync_previews()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.sync_previews(hidden=True)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange:
            self.sync_previews()

    def open_page(self, index=0):
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.step(index)

    def closeEvent(self, event):
        if self.quitting:
            event.accept()
        else:
            event.ignore()
            self.fold()

    def shutdown(self, *, allow_update=True):
        if self.quitting:
            return
        self.quitting = True
        self.updater.stop()
        if allow_update and self.updater.ready and self.updater.automatic:
            self.updater.apply()
        self.stop_scan()
        self.timer.stop()
        self.courier.shutdown()
        self.letter_player.stop()
        self.scenery.player.stop()
        if self.tray:
            self.tray.hide()
        self.desktop.hide()
        self.hide()
        self.v.close()
        QApplication.quit()


def application():
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("BiDuanWindow")
    app.setApplicationVersion(VERSION)
    app.setApplicationDisplayName("彼端 · 窗边")
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    app.setStyleSheet((ROOT / "style.qss").read_text(encoding="utf-8"))
    app.setWindowIcon(QIcon(str(ASSETS / "branding" / "biduan-window.ico")))
    return app


def main():
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("BiDuan.WindowSeat")
    app = application()
    from PySide6.QtNetwork import QLocalServer, QLocalSocket

    probe = "--check-startup" in sys.argv
    isolated = probe or "--isolated-session" in sys.argv
    test_port = 0
    if "--loopback-service" in sys.argv:
        try:
            test_port = int(sys.argv[sys.argv.index("--loopback-service") + 1])
        except (ValueError, IndexError):
            return 2
        if not isolated or probe or not 1 <= test_port <= 65535:
            return 2
    path = (
        Path(tempfile.mkdtemp(prefix="bd-window-check-"))
        if isolated
        else Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
    )
    path.mkdir(parents=True, exist_ok=True)
    instance = "BiDuanWindow-" + hashlib.sha256(str(path).encode()).hexdigest()[:16]
    lock = QLockFile(str(path / "running.lock"))
    if not lock.tryLock(150):
        socket = QLocalSocket()
        socket.connectToServer(instance)
        if socket.waitForConnected(1600):
            socket.write(b"open")
            socket.waitForBytesWritten(550)
            socket.disconnectFromServer()
        else:
            QMessageBox.information(
                None, "彼端", "彼端正在启动或已运行，请从系统托盘打开。"
            )
        return 0
    try:
        try:
            window = Home(path, with_tray=not probe, local_test=isolated, probe=probe)
            if isolated:
                window.setWindowTitle("彼端 · 窗边 · 隔离测试")
                window.launch.setEnabled(False)
            if test_port:
                window.relay.setText(f"http://127.0.0.1:{test_port}/pair")
                window.relay.setReadOnly(True)
        except (
            OSError,
            sqlite3.Error,
            CryptoError,
            ValueError,
            RuntimeError,
            TypeError,
            KeyError,
        ) as exc:
            if probe:
                return 1
            QMessageBox.critical(
                None,
                "暂时打不开彼端",
                "无法读取程序资源或本机存档，未重置身份。请稍后重试。\n"
                + type(exc).__name__,
            )
            return 1
        server = QLocalServer()
        server.setSocketOptions(QLocalServer.UserAccessOption)

        def focus():
            other = server.nextPendingConnection()
            if other:
                other.disconnectFromServer()
                other.deleteLater()
            window.open_page(0)

        server.newConnection.connect(focus)
        server.listen(instance)
        if (
            window.updater.ready
            and window.updater.automatic
            and window.updater.apply(reopen=True, tray="--tray" in sys.argv)
        ):
            window.shutdown(allow_update=False)
            return 0
        if probe:
            window.desktop.hide()
            QTimer.singleShot(400, window.shutdown)
        elif "--tray" not in sys.argv or not window.tray:
            window.show()
        app.aboutToQuit.connect(lambda: window.shutdown(allow_update=False))
        return app.exec()
    finally:
        lock.unlock()


if __name__ == "__main__":
    sys.exit(main())
