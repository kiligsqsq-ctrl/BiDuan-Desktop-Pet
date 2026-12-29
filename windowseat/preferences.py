"""Desktop, startup and release preferences."""

import subprocess
import sys
import time
import winreg
from pathlib import Path

from app_version import VERSION
from controls import action_menu, button, label, rule, strip
from motion import IDLE, POOL, ROLE, ROOT, ROSE, icon, poster
from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import QCheckBox, QProgressBar, QSlider

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = "BiDuanWindow"


def startup_command():
    args = [sys.executable]
    if not getattr(sys, "frozen", False):
        args.append(str(Path(__file__).with_name("main.py")))
    return subprocess.list2cmdline(args + ["--tray"])


def autostart():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return (
                winreg.QueryValueEx(k, VALUE)[0].strip().lower()
                == startup_command().lower()
            )
    except OSError:
        return False


class Preferences:
    def preferences_page(self):
        page = self.page()
        page.setSpacing(8)
        page.addWidget(label("桌面偏好", "title"))
        row = strip(page)
        row.addWidget(label("桌面角色", "subtitle"))
        row.addStretch()
        self.casts = []
        for i, k in enumerate(IDLE):
            btn = button(" " + ROLE[i], lambda a=i: self.set_role(a), style="cast")
            btn.setIcon(QIcon(poster(k)))
            btn.setIconSize(QSize(44, 44))
            btn.setCheckable(True)
            btn.setFixedHeight(56)
            row.addWidget(btn)
            self.casts.append(btn)
        self.pin_btn = button(" 恢复默认待机", self.clear_pin, "rotate-ccw", "light")
        page.addWidget(self.pin_btn)
        self.reset_btn = button(
            " 自定义动作", self.reset_options, "rotate-ccw", "light"
        )
        page.addWidget(self.reset_btn)
        page.addWidget(label("角色大小", "subtitle"))
        row = strip(page)
        self.scale = QSlider(Qt.Horizontal)
        self.scale.setAccessibleName("桌宠大小")
        self.scale.setRange(64, 168)
        self.scale.setSingleStep(8)
        self.scale.setPageStep(8)
        self.scale.setValue(self.v.get("edge", 104))
        self.scale.valueChanged.connect(self.change_size)
        self.readout = label(str(self.scale.value()) + " px", "description")
        self.readout.setFixedWidth(55)
        row.addWidget(
            button(
                "",
                lambda: self.scale.setValue(self.scale.value() - 8),
                "minus",
                "step",
                "缩小",
            )
        )
        row.addWidget(self.scale, 1)
        row.addWidget(
            button(
                "",
                lambda: self.scale.setValue(self.scale.value() + 8),
                "plus",
                "step",
                "放大",
            )
        )
        row.addWidget(self.readout)
        row.addWidget(
            button(
                "",
                lambda: self.scale.setValue(104),
                "rotate-ccw",
                "step",
                "还原为 104 px",
            )
        )
        row = strip(page)
        self.locate_btn = button(" 找回桌宠", self.locate, "focus", "light")
        row.addWidget(self.locate_btn)
        self.visibility = button(" 隐藏桌宠", self.toggle_visible, "eye-off", "light")
        row.addWidget(self.visibility)
        row.addStretch()
        self.toggle = button(" 安静陪伴", self.toggle_quiet, "moon", "quiet")
        self.toggle.setCheckable(True)
        row.addWidget(self.toggle)
        rule(page)
        row = strip(page)
        row.addWidget(label("桌面跟随", "subtitle"))
        row.addStretch()
        self.follows = []
        for i, name in enumerate(("我的状态", "对方状态")):
            btn = button(
                name, lambda flag=bool(i): self.set_follow(flag), style="segment"
            )
            btn.setCheckable(True)
            self.follows.append(btn)
            row.addWidget(btn)
        self.follow_note = label("", "description", True)
        page.addWidget(self.follow_note)
        row = strip(page)
        row.addWidget(label("本机近况", "subtitle"))
        row.addStretch()
        self.end_modes = []
        for flag, text in enumerate(("手动结束", "1 小时")):
            mode = button(
                text,
                lambda timed=bool(flag): self.change_timing(timed),
                style="segment",
            )
            mode.setCheckable(True)
            self.end_modes.append(mode)
            row.addWidget(mode)
        row = strip(page)
        row.addWidget(label("动作轮换", "subtitle"))
        row.addStretch()
        self.intervals = {}
        for i in [10, 30, 60, 300]:
            btn = button(
                f"{i} 秒" if i < 300 else "5 分钟",
                lambda x=i: self.set_interval(x),
                style="segment",
            )
            btn.setCheckable(True)
            self.intervals[i] = btn
            row.addWidget(btn)
        self.play_new = QCheckBox("收到新动作时，在桌面播放一次")
        self.play_new.setChecked(self.v.get("play_new", False))
        self.play_new.clicked.connect(lambda flag: self.store("play_new", flag))
        page.addWidget(self.play_new, 0, Qt.AlignLeft)
        rule(page)
        row = strip(page)
        self.launch = QCheckBox("开机时启动彼端，只显示桌宠")
        self.launch.setChecked(autostart() if not self.local_test else False)
        self.launch.clicked.connect(self.toggle_startup)
        row.addWidget(self.launch)
        row.addStretch()
        self.on_top = QCheckBox("桌宠置顶")
        self.on_top.setChecked(self.v.get("top", True))
        self.on_top.clicked.connect(self.change_top)
        row.addWidget(self.on_top)
        rule(page)
        row = strip(page)
        self.auto_update = QCheckBox("自动更新")
        self.auto_update.setToolTip(
            "启动后定期从 GitHub 检查并下载正式版，退出时自动覆盖升级"
        )
        self.auto_update.clicked.connect(self.updater.set_auto)
        row.addWidget(self.auto_update)
        row.addWidget(label("v" + VERSION, "tiny"))
        row.addStretch()
        self.update_action = button(
            " 检查更新", self.updater.action, "refresh-cw", "light"
        )
        self.update_action.setMinimumWidth(118)
        row.addWidget(self.update_action)
        self.update_note = label("", "description", True)
        page.addWidget(self.update_note)
        self.update_bar = QProgressBar()
        self.update_bar.setTextVisible(False)
        self.update_bar.setFixedHeight(5)
        self.update_bar.setAccessibleName("下载进度")
        self.update_bar.setRange(0, 100)
        self.update_bar.hide()
        page.addWidget(self.update_bar)
        foot = strip(page)
        self.pair_short = button(" 管理双人连接", lambda: self.step(4), "link", "link")
        foot.addWidget(self.pair_short)
        foot.addStretch()
        foot.addWidget(button(" 使用说明", self.guide, "notebook-text", "link"))
        foot.addWidget(button(" 退出彼端", self.shutdown, "power", "link"))
        page.addStretch()

    def render_updates(self):
        u = self.updater
        self.auto_update.setChecked(u.automatic)
        self.auto_update.setEnabled(u.supported)
        if u.busy:
            title, glyph = "取消下载" if u.downloading else "取消检查", "x"
        elif u.ready:
            title, glyph = "立即更新", "arrow-up-right"
        elif u.release and not u.automatic:
            title, glyph = "下载新版", "arrow-right"
        else:
            title, glyph = "检查更新", "refresh-cw"
        self.update_action.setEnabled(
            u.supported and (u.ready or not self.courier.paused)
        )
        self.update_action.setIcon(icon(glyph, ROSE))
        self.update_action.setText(" " + title)
        self.update_action.setAccessibleName(title)
        self.update_action.setToolTip("退出、安装并重新启动" if u.ready else title)
        self.update_note.setText(
            "联网已暂停" if self.courier.paused and not u.ready else u.message
        )
        self.update_bar.setVisible(u.downloading)
        if u.downloading:
            self.update_bar.setValue(u.progress)
        if self.tray:
            self.tray_update.setText(
                "新版已就绪" if u.ready else ("正在更新" if u.busy else "检查更新")
            )
            self.tray_update.setEnabled(u.supported)

    def guide(self):
        pdf = ROOT / "guide.pdf"
        if not pdf.exists() or not QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(pdf))
        ):
            self.toast("暂时无法打开，请用 PDF 阅读器查看使用说明")

    def change_top(self, checked):
        self.store("top", checked)
        shown = self.desktop.isVisible()
        self.desktop.setWindowFlag(Qt.WindowStaysOnTopHint, checked)
        if shown:
            self.desktop.show()

    def toggle_startup(self, flag):
        if self.local_test:
            self.launch.setChecked(False)
            return
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE
            ) as k:
                if flag:
                    winreg.SetValueEx(k, VALUE, 0, winreg.REG_SZ, startup_command())
                elif autostart():
                    winreg.DeleteValue(k, VALUE)
        except OSError:
            self.toast("无法改变开机启动，请检查 Windows 设置")
        self.launch.setChecked(autostart())

    def change_size(self, value):
        self.desktop.set_size(value)
        self.readout.setText(f"{value} px")
        self.store("edge", value)
        self.remember_pos()

    def set_role(self, role):
        if self.name.text() == ROLE[self.who]:
            self.name.setText(ROLE[role])
        self.who = role
        self.store("role", role)
        self.scenery.player.stop()
        self.desktop.rest()
        self.show_pet()
        self.scenery.rest()
        if self.folder in POOL or self.term.text().strip():
            self.filter_items()
        if not self.quiet and not self.display() and not self.idle_key():
            self.desktop.play("wave" if role else "hello")

    def clear_pin(self):
        self.store("pinned:" + str(self.who), "")
        self.desktop.rest()
        self.refresh()

    def reset_options(self):
        names = [
            ("还原" + s + " · " + self.title_for(key)[:14], s)
            for s, key in self.overrides().items()
        ]
        action_menu(self.reset_btn, names, self.reset_override)

    def reset_override(self, status):
        assignments = self.v.get("assign:" + str(self.who), {})
        assignments.pop(status, None)
        self.store("assign:" + str(self.who), assignments)
        self.desktop.context = None
        self.desktop.rest()
        self.update_rotation_controls()
        self.refresh()

    def set_interval(self, value):
        self.interval = value
        self.store("interval", value)
        self.desktop.rest()
        self.refresh()

    def change_timing(self, timed):
        self.timed_status = timed
        self.store("timed_status", timed)
        if self.local_status:
            self.local_until = int(time.time()) + 3600 if timed else 0
            self.store("mine", [self.local_status, self.local_until])
        self.refresh()

    def set_follow(self, value):
        self.follow = bool(value and self.link.paired)
        self.store("follow:" + self.link.room, self.follow)
        self.desktop.rest()
        self.refresh()

    def toggle_quiet(self):
        self.quiet = not self.quiet
        self.store("quiet", self.quiet)
        self.sync_previews()
        self.desktop.rest()
        self.refresh()
        self.toast("已安静收信" if self.quiet else "已恢复陪伴")

    def update_prefs(self):
        for i, b in enumerate(self.end_modes):
            b.setChecked(i == int(self.timed_status))
        for i, b in enumerate(self.casts):
            b.setChecked(i == self.who)
        self.toggle.setChecked(self.quiet)
        self.toggle.setText(" 安静中" if self.quiet else " 安静陪伴")
        for i, b in enumerate(self.follows):
            b.setEnabled(not i or self.link.paired)
            b.setChecked(i == int(self.follow))
        for value, b in self.intervals.items():
            b.setChecked(value == self.interval)
        self.visibility.setText(
            " 隐藏桌宠" if self.desktop.isVisible() else " 显示桌宠"
        )
        k = self.idle_key()
        self.pin_btn.setVisible(bool(k))
        custom = self.overrides()
        self.reset_btn.setVisible(bool(custom))
        self.reset_btn.setText(f" 还原自定义动作 · {len(custom)} 项")
        if k:
            self.pin_btn.setText(" " + self.title_for(k)[:12] + "   ·   恢复默认待机")
