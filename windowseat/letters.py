"""Private mailbox, encrypted drafts and explicitly requested replies."""

from datetime import datetime

from bond import MAX_CHARS
from controls import NoteBox, action_menu, button, label, layout, rule, strip
from motion import LABELS, MUTED, ROSE, Player, poster
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QTextOption
from PySide6.QtWidgets import QPlainTextEdit, QWidget

DELIVERY = {
    "pending": "待发送",
    "relay": "已交中继",
    "received": "设备已收",
    "expired": "未确认",
    "stopped": "已停发",
}


class Mailbox:
    def mail_page(self):
        items = self.page()
        self.mailtitle = label("信箱", "title")
        row = strip(items)
        row.addWidget(self.mailtitle)
        row.addStretch()
        self.previous = button(" 旧信箱", self.archives, "archive", "light")
        row.addWidget(self.previous)
        self.mail_note = label("", "description", True)
        items.addWidget(self.mail_note)
        self.box = NoteBox()
        self.detail = None
        self.archive = ""
        self.mail_limit = 24
        self.box.textChanged.connect(self.draft_note)
        items.addWidget(self.box)
        row = strip(items)
        self.counter = label("", "description")
        row.addWidget(self.counter)
        row.addStretch()
        self.post = button(" 送出纸条", self.submit, "send", "primary", "", "#fff")
        row.addWidget(self.post)
        rule(items)
        self.mail_area = QWidget()
        self.mailrows = layout(self.mail_area, space=8)
        items.addWidget(self.mail_area)
        self.paper = QWidget()
        inside = layout(self.paper, space=15)
        self.up = button(" 返回信箱", self.list_mail, "arrow-left", "light")
        inside.addWidget(self.up, 0, Qt.AlignLeft)
        self.subject = label("", "subtitle", True)
        inside.addWidget(self.subject)
        self.illustration = label()
        self.illustration.setAlignment(Qt.AlignCenter)
        self.illustration.setFixedHeight(155)
        self.letter_player = Player(
            self.illustration, self.set_letter_frame, self.letter_rest
        )
        inside.addWidget(self.illustration)
        self.body = QPlainTextEdit()
        self.body.setObjectName("paper")
        self.body.setReadOnly(True)
        self.body.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.body.setAccessibleName("来信内容")
        self.body.setMinimumHeight(78)
        self.body.setMaximumHeight(162)
        self.body.setTabChangesFocus(True)
        inside.addWidget(self.body)
        row = strip(inside)
        self.replay = button(" 再播一次", self.play_letter, "play", "light")
        row.addWidget(self.replay)
        row.addStretch()
        self.return_hug = button(
            " 回个抱抱", self.answer, "heart", "primary", "", "#fff"
        )
        row.addWidget(self.return_hug)
        items.addWidget(self.paper)
        self.paper.hide()
        items.addStretch()
        self.draft_note()

    def draft_note(self):
        text = self.box.toPlainText()
        if self.link.paired and not self.loading:
            self.store("draft:" + self.link.room, text)
        self.counter.setText(f"{len(text)} / {MAX_CHARS}")
        self.post.setEnabled(
            self.link.paired and bool(text.strip()) and len(text) <= MAX_CHARS
        )

    def submit(self):
        if self.send("", self.box.toPlainText()):
            self.box.clear()

    def archives(self):
        items = [("当前信箱", "")]
        for room in self.v.get("archives", []):
            record = self.v.get("archive:" + room)
            items.append(
                (
                    record["name"]
                    + "  ·  "
                    + datetime.fromtimestamp(record["date"]).strftime("%Y.%m.%d"),
                    room,
                )
            )
        action_menu(self.previous, items, self.select_archive)

    def select_archive(self, room):
        self.archive = room
        self.mail_limit = 24
        self.list_mail()

    def more_letters(self):
        self.mail_limit += 24
        self.list_mail()

    def list_mail(self):
        self.letter_player.stop()
        self.detail = None
        self.paper.hide()
        self.body.clear()
        self.mail_area.show()
        room = self.archive or self.link.room
        enabled = self.link.paired and not self.archive
        for w in (self.box, self.counter, self.post):
            w.setVisible(enabled)
        self.previous.setVisible(bool(self.v.get("archives", [])))
        self.previous.setText(" 切换信箱" if self.archive else " 旧信箱")
        self.mailtitle.setText("旧信箱" if self.archive else "信箱")
        head = (
            "与 "
            + self.v.get("archive:" + self.archive)["name"]
            + " 的本机历史，只读。"
            if self.archive
            else (
                "未送达的信在本机保留，最多自动重试 7 天。"
                if enabled
                else "完成配对后，可以在这里收发动作和纸条。"
            )
        )
        self.mail_note.setText(head)
        while self.mailrows.count():
            widget = self.mailrows.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        rows = (
            self.v.rows(room, limit=self.mail_limit + 1)
            if self.archive or self.link.paired
            else []
        )
        if not rows:
            pic = label()
            pic.setAlignment(Qt.AlignCenter)
            pic.setPixmap(
                poster("letter").scaled(
                    124, 124, Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
            )
            self.mailrows.addWidget(pic)
            if enabled:
                empty = label("还没有来信", "description")
                empty.setAlignment(Qt.AlignCenter)
                self.mailrows.addWidget(empty)
            elif not self.archive:
                self.mailrows.addWidget(
                    button(
                        " 去配对", lambda: self.step(4), "link", "primary", tint="#fff"
                    )
                )
        for r in rows[: self.mail_limit]:
            incoming = not r["outgoing"]
            flag = (
                ("未拆" if not r["opened"] else "收到了")
                if incoming
                else DELIVERY[r["state"]]
            )
            title = "回抱" if r["parent"] else LABELS.get(r["gesture"], "小纸条")
            moment = datetime.fromtimestamp(r["stamp"] / 1000).strftime("%m/%d  %H:%M")
            text = f"{'收到' if incoming else '送出'}   ·   {title}        {moment}       {flag}"
            row = button(
                "  " + text,
                lambda key=r["ident"]: self.open_letter(key),
                "mail" if incoming else "send",
                "letter",
                tint=ROSE if incoming else MUTED,
            )
            row.setProperty("unread", not r["opened"])
            row.setIcon(QIcon(poster(r["gesture"] or "letter")))
            row.setIconSize(QSize(46, 46))
            self.mailrows.addWidget(row)
        if len(rows) > self.mail_limit:
            self.mailrows.addWidget(
                button("更早的信", self.more_letters, "chevron-down", "light")
            )

    def open_received(self):
        self.open_page(2)
        key = self.v.next_unread(self.link.room)
        if self.link.paired and key:
            self.open_letter(key)

    def open_letter(self, ident):
        room = self.archive or self.link.room
        r = self.v.letter(room, ident)
        if not r:
            return
        self.letter_player.stop()
        self.detail = r
        self.v.opened(room, ident)
        self.mail_area.hide()
        for w in (self.box, self.counter, self.post):
            w.hide()
        self.paper.show()
        self.previous.hide()
        self.mailtitle.setText("我送出的" if r["outgoing"] else "这封来信")
        self.mail_note.setText(
            datetime.fromtimestamp(r["stamp"] / 1000).strftime("%Y.%m.%d    %H:%M")
            + ("    ·    " + DELIVERY[r["state"]] if r["outgoing"] else "")
        )
        self.subject.setText(
            "回抱" if r["parent"] else LABELS.get(r["gesture"], "小纸条")
        )
        self.body.setPlainText(r["body"])
        self.body.setFixedHeight(
            max(
                78,
                min(162, 38 + 25 * (len(r["body"]) // 30 + r["body"].count("\n") + 1)),
            )
        )
        self.body.setVisible(bool(r["body"]))
        self.illustration.setVisible(True)
        self.letter_rest()
        self.replay.setVisible(bool(r["gesture"]))
        self.return_hug.setVisible(not r["outgoing"] and not self.archive)
        answered = bool(self.v.answer(room, ident))
        self.return_hug.setEnabled(not answered)
        self.return_hug.setText(" 已回抱" if answered else " 回个抱抱")
        self.play_letter()
        self.refresh()
        self.scrollers[2].verticalScrollBar().setValue(0)

    def set_letter_frame(self, pix):
        self.illustration.setPixmap(
            pix.scaled(160, 155, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        )

    def letter_rest(self):
        if self.detail:
            self.set_letter_frame(poster(self.detail["gesture"] or "letter"))

    def play_letter(self):
        if self.detail:
            key = self.detail["gesture"] or "letter"
            self.letter_player.play(key)
            if not self.quiet and not self.archive:
                self.desktop.play(key)

    def answer(self):
        if self.detail and not self.archive:
            self.send("hug", parent=self.detail["ident"])
