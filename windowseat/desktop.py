"""Transparent interactive desktop with interruptible motion and no message text."""

import random
from time import monotonic

from motion import IDLE, Player, icon, neutral, paint_sprite, poster
from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QApplication, QMenu, QWidget


def work_area(point):
    screen = QGuiApplication.screenAt(point) or QGuiApplication.primaryScreen()
    return screen.availableGeometry()


class Desktop(QWidget):
    def __init__(self, owner):
        super().__init__(
            None,
            Qt.Tool
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.WindowDoesNotAcceptFocus,
        )
        self.owner = owner
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setCursor(Qt.PointingHandCursor)
        self.pix = poster(IDLE[0])
        self.player = Player(self, self.set_frame, self.rest)
        self.idle = QTimer(self)
        self.idle.setSingleShot(True)
        self.idle.setTimerType(Qt.PreciseTimer)
        self.idle.timeout.connect(self.idle_moment)
        self.single = QTimer(self)
        self.single.setSingleShot(True)
        self.single.timeout.connect(self.tapped)
        self.hover = QTimer(self)
        self.hover.setSingleShot(True)
        self.hover.timeout.connect(self.peek)
        self.peek_after = 0.0
        self.head_hit = False
        self.last_tap = ""
        self.press = None
        self.envelope_hit = False
        self.dragging = False
        self.last = ""
        self.context = None
        self.pool = ()
        self.remaining = []
        self.rotate_at = 0
        self.actor = owner.who
        self.status = ""
        self.set_size(104)

    def set_size(self, size):
        base = self.geometry().bottomLeft() + QPoint(self.width() // 2, 0)
        self.edge = max(64, min(168, int(size)))
        self.setFixedSize(self.edge, self.edge)
        self.constrain(base - QPoint(self.edge // 2, self.edge - 1))
        self.update()

    def constrain(self, point):
        box = work_area(point + QPoint(self.width() // 2, self.height() // 2))
        self.move(
            max(box.left(), min(box.right() - self.width() + 1, point.x())),
            max(box.top(), min(box.bottom() - self.height() + 1, point.y())),
        )

    def set_frame(self, pix):
        self.pix = pix
        self.update()
        stage = getattr(self.owner, "scenery", None)
        if stage and stage.isVisible() and not stage.player.key:
            stage.rest()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        paint_sprite(painter, self.pix, self.width() / 2, self.height(), self.edge)
        if self.has_mail():
            badge = self.badge()
            painter.setBrush(QColor("#b33456"))
            painter.setPen(QColor("#fff8f8"))
            painter.drawEllipse(badge.adjusted(1, 1, -1, -1))
            icon("mail", "#ffffff").paint(painter, badge.adjusted(6, 6, -6, -6))
        painter.end()

    def has_mail(self):
        return self.owner.unread > 0 and not self.owner.quiet and not self.dragging

    def badge(self):
        return QRect(self.width() - 28, 1, 27, 27)

    def rest(self):
        if self.dragging:
            return
        self.idle.stop()
        status = self.owner.display()
        actor = self.owner.display_actor()
        self.actor, self.status = actor, status
        self.pool = tuple(self.owner.status_pool(status)) if status else ()
        context = (actor, status, self.owner.interval, self.pool)
        if self.context != context:
            self.context = context
            self.last = ""
            self.rotate_at = 0
            self.remaining = []
        if not self.isVisible():
            self.player.stop()
            stage = getattr(self.owner, "scenery", None)
            if stage and not stage.player.key:
                stage.rest()
            return
        if status:
            self.idle_moment()
            return
        key = self.owner.idle_key() if not self.owner.follow else ""
        if key and not self.owner.quiet:
            self.loop(key)
            return
        self.player.stop()
        self.set_frame(self.still(key or IDLE[actor]))
        if not self.owner.quiet and not self.owner.follow:
            self.idle.start(random.randint(28000, 52000))

    def still(self, key):
        try:
            return poster(key, path=self.owner.media_path(key))
        except (OSError, ValueError):
            return neutral(self.actor)

    def start_clip(self, key, loop=False, once=False):
        try:
            self.player.play(key, loop=loop, once=once, path=self.owner.media_path(key))
            return True
        except (OSError, ValueError):
            if self.owner.media_path(key):
                self.owner.failed_media.add(key)
            self.player.stop()
            self.set_frame(neutral(self.actor))
            self.owner.toast("本机 GIF 暂时无法播放，已使用默认形象")
            return False

    def loop(self, key):
        if (
            self.player.key != key
            or self.player.repeat != -1
            or not self.player.timer.isActive()
        ):
            self.start_clip(key, loop=True)

    def ensure_playing(self):
        if self.dragging or self.press is not None:
            return
        if self.owner.display() != self.status or (
            self.status and tuple(self.owner.status_pool(self.status)) != self.pool
        ):
            self.rest()
            return
        if self.owner.quiet or not self.isVisible() or self.player.timer.isActive():
            return
        # A suspended timer or invalid user GIF must not leave a selected status frozen.
        if self.pool or (
            not self.status and not self.owner.follow and self.owner.idle_key()
        ):
            self.rest()

    def idle_moment(self):
        if not self.isVisible() or self.dragging:
            return
        if self.owner.display() != self.status:
            self.rest()
            return
        if not self.status:
            if not self.owner.quiet and not self.owner.follow:
                self.play(
                    random.choice(["wave", "pink-love", "a13"])
                    if self.actor
                    else random.choice(["blink", "idle", "a6904"])
                )
            return
        pool = self.pool
        if tuple(self.owner.status_pool(self.status)) != pool:
            self.rest()
            return
        if not pool:
            self.last = ""
            self.player.stop()
            self.set_frame(neutral(self.actor))
            return
        if self.last not in pool or monotonic() >= self.rotate_at:
            # Shuffle without replacement; never repeat across a cycle boundary.
            if not self.remaining:
                self.remaining = list(pool)
                random.shuffle(self.remaining)
                if len(pool) > 1 and self.remaining[-1] == self.last:
                    self.remaining[0], self.remaining[-1] = (
                        self.remaining[-1],
                        self.remaining[0],
                    )
            self.last = self.remaining.pop()
            self.rotate_at = monotonic() + self.owner.interval
        if self.owner.quiet:
            self.player.stop()
            self.set_frame(self.still(self.last))
            return
        # The GIF frame clock and the timer that picks another clip are independent.
        self.loop(self.last)
        if len(pool) > 1:
            self.idle.start(max(1, round((self.rotate_at - monotonic()) * 1000)))

    def play(self, key, *, once=False):
        if self.dragging or not self.isVisible():
            return
        self.idle.stop()
        if not self.start_clip(key, once=once):
            self.rest()

    def tapped(self):
        if self.envelope_hit and self.has_mail():
            self.owner.open_received()
            return
        if self.head_hit:
            choices = (
                ("pink-love", "wave") if self.actor else ("heart", "a10173", "blink")
            )
        else:
            choices = (
                ("a10", "a15", "a13") if self.actor else ("a4023", "a3578", "a2873")
            )
        self.last_tap = random.choice([key for key in choices if key != self.last_tap])
        self.play(self.last_tap)

    def enterEvent(self, event):
        if monotonic() >= self.peek_after:
            self.hover.start(850)

    def leaveEvent(self, event):
        self.hover.stop()

    def peek(self):
        if (
            self.owner.quiet
            or self.owner.follow
            or self.status
            or self.dragging
            or self.press is not None
            or self.single.isActive()
            or self.player.key
            or not self.isVisible()
            or self.has_mail()
            or self.owner.idle_key()
            or monotonic() < self.peek_after
        ):
            return
        self.peek_after = monotonic() + 35
        self.play("a10" if self.actor else "blink", once=True)

    def mousePressEvent(self, event):
        self.hover.stop()
        self.single.stop()
        if event.button() == Qt.LeftButton:
            self.head_hit = event.position().y() < self.height() * 0.52
            self.envelope_hit = self.has_mail() and self.badge().contains(
                event.position().toPoint()
            )
            self.press = event.globalPosition().toPoint()
            self.offset = self.press - self.pos()
            self.dragging = False
        elif event.button() == Qt.RightButton:
            self.menu(event.globalPosition().toPoint())

    def mouseMoveEvent(self, event):
        if self.press is None:
            return
        point = event.globalPosition().toPoint()
        if not self.dragging:
            if (point - self.press).manhattanLength() < 6:
                return
            self.dragging = True
            self.idle.stop()
            self.setCursor(Qt.ClosedHandCursor)
            self.start_clip(
                self.owner.overrides().get(
                    "拖动", "pink-drag" if self.actor else "lift"
                ),
                True,
            )
        self.constrain(point - self.offset)
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton or self.press is None:
            return
        self.press = None
        if self.dragging:
            self.dragging = False
            self.setCursor(Qt.PointingHandCursor)
            self.owner.remember_pos()
            self.rest()
        else:
            self.single.start(QApplication.doubleClickInterval())

    def mouseDoubleClickEvent(self, event):
        self.press = None
        self.single.stop()
        self.owner.open_page(0)

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta:
            self.owner.scale.setValue(self.edge + (8 if delta > 0 else -8))
            event.accept()

    def menu(self, point):
        menu = QMenu(self)

        def action(key, title, fn):
            control = menu.addAction(icon(key), title)
            control.triggered.connect(lambda _=False: fn())

        if self.owner.link.paired:
            action("heart", "给对方送个抱抱", lambda: self.owner.send("hug"))
        else:
            action("link", "邀请另一半", lambda: self.owner.open_page(4))
        action("mail", "信箱", self.owner.open_received)
        action("clapperboard", "动作册", lambda: self.owner.open_page(1))
        if self.owner.local_status:
            action("shuffle", "调整我的近况动作", self.owner.edit_my_rotation)
        menu.addSeparator()
        action(
            "moon",
            "结束安静" if self.owner.quiet else "安静陪伴",
            self.owner.toggle_quiet,
        )
        action("settings", "大小与偏好", lambda: self.owner.open_page(3))
        action("house", "回到小窝", lambda: self.owner.open_page(0))
        action("eye-off", "隐藏桌宠", self.owner.hide_pet)
        action("power", "退出彼端", self.owner.shutdown)
        menu.exec(point)
        menu.deleteLater()

    def showEvent(self, event):
        self.rest()

    def hideEvent(self, event):
        self.press = None
        self.dragging = False
        self.setCursor(Qt.PointingHandCursor)
        self.idle.stop()
        self.player.stop()
        self.single.stop()
        self.hover.stop()
        stage = getattr(self.owner, "scenery", None)
        if stage and not stage.player.key:
            stage.rest()
