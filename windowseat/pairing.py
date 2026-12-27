"""Explicit two-party pairing. No API credentials, clipboard reads or automatic sign-up."""

from datetime import datetime

from bond import DEFAULT_RELAY, dedicated_service
from controls import button, label, layout, rule, strip
from motion import IDLE, ROLE, ROSE, poster
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QCheckBox, QLineEdit, QMessageBox, QWidget


class PairPage:
    def pair_page(self):
        page = self.page()
        row = strip(page)
        row.addWidget(label("两个人", "title"))
        row.addStretch()
        self.network = label("", "confirmed")
        row.addWidget(self.network)
        self.welcome = QWidget()
        page.addWidget(self.welcome)
        body = layout(self.welcome, space=12)
        body.addWidget(label("只连接彼此，双方确认后才配对。", "description", True))
        row = strip(body)
        self.actors = []
        for i, key in enumerate(IDLE):
            btn = button("  " + ROLE[i], lambda a=i: self.set_role(a), style="cast")
            btn.setIcon(QIcon(poster(key)))
            btn.setIconSize(QSize(64, 64))
            btn.setCheckable(True)
            btn.setFixedHeight(86)
            row.addWidget(btn, 1)
            self.actors.append(btn)
        self.name = QLineEdit()
        self.name.setMaxLength(12)
        self.name.setPlaceholderText("你的昵称")
        self.name.setAccessibleName("我的昵称")
        self.name.setText(self.v.get("nickname", ROLE[self.who]))
        body.addWidget(self.name)
        rule(body)
        row = strip(body)
        self.modes = []
        for i, t in enumerate(("发起邀请", "我有邀请码")):
            btn = button(t, lambda n=i: self.pair_mode(n), style="segment")
            btn.setCheckable(True)
            btn.setFixedHeight(39)
            row.addWidget(btn, 1)
            self.modes.append(btn)
        self.entry = QLineEdit()
        self.entry.setAccessibleName("对方的邀请码")
        self.entry.setPlaceholderText("粘贴对方发来的 BD1 邀请码")
        self.entry.setClearButtonEnabled(True)
        body.addWidget(self.entry)
        self.explain = label("", "description", True)
        body.addWidget(self.explain)
        self.relay = QLineEdit(self.v.get("relay", DEFAULT_RELAY))
        self.relay.setMaxLength(220)
        self.relay.setAccessibleName("HTTPS 中继地址")
        self.relay.setPlaceholderText(DEFAULT_RELAY)
        self.relay.hide()
        self.relay_edit = button(
            "更换中继",
            lambda: self.relay.setVisible(not self.relay.isVisible()),
            "settings",
            "link",
        )
        row = strip(body)
        row.addWidget(label("连接服务", "tiny"))
        self.address = label(self.relay.text()[:34], "tiny")
        self.relay.textChanged.connect(lambda t: self.address.setText(t[:34]))
        row.addWidget(self.address)
        row.addStretch()
        row.addWidget(self.relay_edit)
        body.addWidget(self.relay)
        self.relay_info = label("", "tiny", True)
        body.addWidget(self.relay_info)
        self.consent = QCheckBox("同意通过以上中继建立双人连接")
        self.relay.textChanged.connect(self.relay_note)
        self.relay_note()
        self.consent.toggled.connect(self.enable_begin)
        body.addWidget(self.consent, 0, Qt.AlignLeft)
        self.begin = button("", self.start_link, "link", "primary", tint="#ffffff")
        self.begin.setFixedHeight(44)
        body.addWidget(self.begin)
        self.entry.textChanged.connect(self.enable_begin)
        self.name.textChanged.connect(self.enable_begin)
        self.pair_mode(0)
        self.progress = QWidget()
        page.addWidget(self.progress)
        body = layout(self.progress, space=13)
        self.pair_pic = label()
        self.pair_pic.setAlignment(Qt.AlignCenter)
        body.addWidget(self.pair_pic)
        self.pair_title = label("", "title", True)
        self.pair_title.setAlignment(Qt.AlignCenter)
        body.addWidget(self.pair_title)
        self.pair_info = label("", "description", True)
        self.pair_info.setAlignment(Qt.AlignCenter)
        body.addWidget(self.pair_info)
        self.verify = label("", "digits")
        self.verify.setAlignment(Qt.AlignCenter)
        body.addWidget(self.verify)
        self.copy = button(
            " 复制一次性邀请码", self.copy_code, "link", "primary", tint="#ffffff"
        )
        row = strip(body)
        row.addWidget(self.copy, 1)
        self.show_code = button("", self.reveal, "eye", "light", "查看邀请码")
        row.addWidget(self.show_code)
        self.invite_view = QLineEdit()
        self.invite_view.setReadOnly(True)
        self.invite_view.setAccessibleName("我的一次性邀请码")
        self.invite_view.hide()
        body.addWidget(self.invite_view)
        self.confirm_btn = button(
            " 数字相同，确认配对", self.approve, "check", "primary", tint="#ffffff"
        )
        body.addWidget(self.confirm_btn)
        self.pair_tip = label("", "description", True)
        body.addWidget(self.pair_tip)
        self.ack_note = label("", "confirmed", True)
        body.addWidget(self.ack_note)
        self.sharing = QCheckBox("将之后由我选择的近况分享给对方（1 小时）")
        self.sharing.clicked.connect(self.toggle_sharing)
        body.addWidget(self.sharing, 0, Qt.AlignLeft)
        rule(body)
        row = strip(body)
        self.pause_net = button("", self.disconnect_net, "cloud-off", "light")
        self.redial = button(" 重新连接", self.reconnect, "refresh-cw", "light")
        row.addWidget(self.pause_net)
        row.addWidget(self.redial)
        row.addStretch()
        self.end_btn = button("", self.end_pair, "x", "link", tint=ROSE)
        row.addWidget(self.end_btn)
        page.addStretch()

    def relay_note(self):
        url = self.relay.text().strip().rstrip("/")
        if url == "https://ntfy.sh":
            msg = "默认使用公共中继，双方无需租服务器或注册。"
        elif dedicated_service(url):
            msg = "双人专用中继，每个邀请仅限两台设备。"
        else:
            msg = "双方须使用同一个可访问的 ntfy 中继。"
        self.relay_info.setText(
            msg
            + "昵称、来信和近况加密发送；中继可见 IP、时间和随机频道，可能暂存密文。"
        )
        self.consent.setChecked(False)

    def pair_mode(self, mode):
        self.joining = bool(mode)
        for i, btn in enumerate(self.modes):
            btn.setChecked(i == mode)
        self.explain.setText(
            "粘贴后加入，与对方核对 8 位数字，再各自确认。"
            if mode
            else "私下发送一次性邀请码，15 分钟内有效。之后双方核对 8 位数字。"
        )
        self.entry.setVisible(self.joining)
        self.begin.setText(" 加入配对" if mode else " 生成一次性邀请")
        self.begin.setAccessibleName(self.begin.text().strip())
        self.enable_begin()

    def enable_begin(self):
        self.begin.setEnabled(
            bool(self.name.text().strip())
            and bool(self.relay.text().strip())
            and self.consent.isChecked()
            and (not self.joining or bool(self.entry.text().strip()))
        )

    def start_link(self):
        try:
            self.link.start(
                self.name.text(),
                self.who,
                self.relay.text(),
                self.entry.text() if self.joining else None,
                local=self.local_test,
            )
        except ValueError as exc:
            self.toast(str(exc))
            return
        self.store("relay", self.link.state["relay"])
        self.store("nickname", self.link.state["name"])
        self.store("paused", False)
        self.entry.clear()
        self.consent.setChecked(False)
        self.courier.bind()
        self.refresh()
        self.scrollers[4].verticalScrollBar().setValue(0)

    def copy_code(self):
        if self.link.code:
            QApplication.clipboard().setText(self.link.code)
            self.toast("邀请码已复制，请私下发给对方")

    def reveal(self):
        show = not self.invite_view.isVisible()
        self.invite_view.setText(self.link.code if show else "")
        self.invite_view.setVisible(show)
        self.show_code.setToolTip("收起邀请码" if show else "查看邀请码")

    def approve(self):
        try:
            self.link.confirm()
        except ValueError as exc:
            self.toast(str(exc))
        self.changed()

    def toggle_sharing(self, flag):
        self.shared = flag
        self.store("shared:" + self.link.room, flag)
        if not flag:
            self.link.share("", 0)
        self.refresh()

    def disconnect_net(self):
        flag = not self.courier.paused
        self.store("paused", flag)
        self.courier.pause(flag)
        self.updater.sync_pause()
        self.desktop.rest()
        self.refresh()

    def reconnect(self):
        self.courier.retry()
        self.refresh()

    def end_pair(self):
        if self.link.paired:
            question = QMessageBox(
                QMessageBox.Question,
                "解除配对",
                "将停止投递所有待发信，原信件转入本机旧信箱。已发给对方的内容无法撤回。",
            )
            ok = question.addButton("解除配对", QMessageBox.DestructiveRole)
            no = question.addButton("取消", QMessageBox.RejectRole)
            question.setDefaultButton(no)
            question.exec()
            if question.clickedButton() is not ok:
                return
        self.courier.break_pair()
        self.changed()

    def update_pair(self):
        active = bool(self.link.state)
        self.network.setText(self.courier.failure or self.courier.note)
        self.welcome.setVisible(not active)
        self.progress.setVisible(active)
        can_copy = (
            active
            and not self.link.paired
            and not self.link.state["side"]
            and not self.link.state["peer"]
        )
        self.show_code.setVisible(can_copy)
        if not can_copy:
            self.invite_view.clear()
            self.invite_view.hide()
        for idx, b in enumerate(self.actors):
            b.setChecked(self.who == idx)
        if not active:
            return
        s = self.link.state
        paired = self.link.paired
        check = bool(s["peer"]) and not paired
        self.pair_pic.setPixmap(
            poster("together" if paired else "letter").scaled(
                124, 124, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
        )
        self.pair_title.setText(
            f"{s['name']}  和  {s['peer_name']}"
            if paired
            else ("请和对方核对数字" if check else "等待另一边加入")
        )
        self.verify.setVisible(check)
        self.verify.setText(self.link.fingerprint if check else "")
        self.copy.setVisible(can_copy)
        self.confirm_btn.setVisible(check and not s["mine"])
        self.sharing.setVisible(paired)
        self.ack_note.setVisible(paired)
        self.sharing.setChecked(self.shared)
        self.pause_net.setText(" 恢复联网" if self.courier.paused else " 暂停联网")
        self.redial.setEnabled(not self.courier.paused)
        self.end_btn.setText(" 解除配对" if paired else " 取消配对")
        if paired:
            self.pair_info.setText("已配对   ·   " + s["relay"][:42])
            self.pair_tip.setText(
                "中继在线只表示本机已连上服务。设备回执表示信已送到，不代表对方已读。"
            )
            stamp = s.get("last_ack")
            receipt = (
                datetime.fromtimestamp(stamp).strftime("%m 月 %d 日 %H:%M")
                if stamp
                else "暂无"
            )
            waiting = self.v.pending(self.link.room)
            self.ack_note.setText(
                f"最近设备回执：{receipt}    ·    待确认 {waiting} 封"
            )
        else:
            secs = max(0, int(s["expires"] - self.link.clock()))
            self.pair_info.setText(
                f"邀请剩余 {secs // 60:02d}:{secs % 60:02d}   ·   " + s["relay"][:34]
            )
            if check:
                self.pair_tip.setText(
                    "你已确认，等待对方确认。"
                    if s["mine"]
                    else f"申请人：{s['peer_name']}。请通过你们平时的联系渠道核对两边的数字。不一致请取消。"
                )
            elif s["side"]:
                self.pair_tip.setText(
                    "邀请已录入。等待对方设备回应，双方请保持彼端运行。"
                )
            else:
                self.pair_tip.setText(
                    "对方在“两个人”里选择“我有邀请码”，粘贴你发去的邀请码。两边都要确认。"
                )
