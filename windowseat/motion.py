"""Direct playback of original transparent GIFs, without drawing or recolouring the actors."""

import json
import sys
import time
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree as ET

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QImageReader, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
ASSETS = ROOT / "assets" if getattr(sys, "frozen", False) else ROOT.parent / "assets"
ART = ROOT / "art"
PACK = ROOT / "pack"
MANIFEST = json.loads((PACK / "catalog.json").read_text(encoding="utf-8"))
ICONS = json.loads((ASSETS / "branding" / "icons.json").read_text(encoding="utf-8"))
ICONS.update(json.loads((ART / "icons-more.json").read_text(encoding="utf-8")))
INK = "#43394c"
ROSE = "#b52f55"
MUTED = "#706878"


@lru_cache(maxsize=256)
def icon(key, color=INK):
    svg = ET.Element(
        "svg",
        xmlns="http://www.w3.org/2000/svg",
        viewBox="0 0 24 24",
        width="24",
        height="24",
        fill="none",
        stroke=color,
        **{
            "stroke-width": "1.9",
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
        },
    )
    for tag, attrs in ICONS[key]:
        ET.SubElement(svg, tag, attrs)
    renderer = QSvgRenderer(ET.tostring(svg))
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    renderer.render(p)
    p.end()
    return QIcon(pix)


CLIPS = {v["key"]: v for v in MANIFEST["clips"]}
# Only the original album IDs can be sent to older versions.
STATUS_CLIPS = {v["key"]: v for v in MANIFEST["status_clips"]}
MEDIA = CLIPS | STATUS_CLIPS
LABELS = {k: v["title"] for k, v in MEDIA.items()}
DUOS = [k for k, v in CLIPS.items() if v["cast"] == "双人"]
PINK_SET = [k for k, v in CLIPS.items() if v["cast"] == "小粉猩"]
ORANGE = [k for k, v in CLIPS.items() if v["cast"] == "小福猩"]
POOL, PINK = MANIFEST["orange"], MANIFEST["pink"]
COMMON = ["hug", "pat", "flower", "stroll", "sleep"]
IDLE = ("idle", "pink-love")
ROLE = ("小福猩", "小粉猩")
THEMES = MANIFEST["themes"]


def original(key):
    if key in CLIPS:
        return PACK / (key + ".gif")
    if key in STATUS_CLIPS:
        return ROOT / "status" / (key + ".gif")
    raise ValueError("没有找到这个动作")


def check_local(path):
    if (
        path.suffix.lower() != ".gif"
        or not path.is_file()
        or path.stat().st_size > 12 * 1024 * 1024
    ):
        raise ValueError("请选择 12 MB 以内的 GIF")
    q = QImageReader(str(path))
    size = q.size()
    if (
        not q.canRead()
        or q.format() != b"gif"
        or not size.isValid()
        or max(size.width(), size.height()) > 1280
    ):
        raise ValueError("GIF 格式或尺寸不合适")
    if (
        not 2 <= q.imageCount() <= 140
        or q.imageCount() * size.width() * size.height() > 65_000_000
    ):
        raise ValueError("请选择 2 至 140 帧的桌宠动图")
    return q


@lru_cache(maxsize=280)
def poster(key, edge=176, path=None, *, first=False):
    q = check_local(path) if path is not None else QImageReader(str(original(key)))
    if max(q.size().width(), q.size().height()) > edge:
        q.setScaledSize(q.size().scaled(edge, edge, Qt.KeepAspectRatio))
    take = {
        "wave": 15,
        "a2": 9,
        "a1430": 5,
        "a119": 4,
        "v1037": 11,
        "a6599": 10,
        "hug": 8,
        "pink-drag": 5,
        "a10": 9,
        "drag": 11,
        "a5166": 8,
        "a8846": 9,
        "a3262": 24,
        "a4032": 10,
        "a11183": 8,
        "a1486": 10,
        "v805": 16,
        "v9866": 15,
        "v4117": 7,
        "v5484": 17,
        "v10585": 23,
        "v6968": 10,
        "v3176": 10,
        "v1546": 10,
        "v7098": 10,
        "v4793": 14,
        "v6928": 4,
        "v4546": 20,
        "v7335": 14,
        "a3542": 6,
        "a532": 6,
        "a5314": 5,
        "a5164": 5,
        "a11334": 7,
        "a5167": 7,
        "a6521": 6,
        "a4025": 6,
        "a2422": 23,
    }.get(key, 0)
    for _ in range(0 if first else min(take, q.imageCount() - 1)):
        q.read()
    pic = QPixmap.fromImage(q.read())
    if pic.isNull():
        raise ValueError("无法加载动作")
    return pic


def neutral(actor):
    # Just the unposed first frame, before the expression changes.
    return poster("a2" if actor else "idle", first=True)


@lru_cache(maxsize=4)
def sequence(key, path=None):
    q = check_local(path) if path is not None else QImageReader(str(original(key)))
    frames = []
    while q.canRead():
        frame = q.read()
        if frame.isNull():
            break
        pix = QPixmap.fromImage(
            frame.scaled(272, 272, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        )
        frames.append((pix, max(20, q.nextImageDelay())))
    if not frames or (
        path is not None and (len(frames) < 2 or len(frames) != q.imageCount())
    ):
        raise ValueError("无法播放该动图")
    return frames


class Player:
    def __init__(self, owner, present, finish):
        self.timer = QTimer(owner)
        self.timer.setSingleShot(True)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.present = present
        self.finish = finish
        self.key = ""
        self.frames = []
        self.index = 0

    def stop(self):
        self.timer.stop()
        self.key = ""
        self.frames = []

    def play(self, key, loop=False, once=False, path=None):
        frames = sequence(key, path)
        self.stop()
        self.frames = frames
        self.key = key
        self.index = 0
        duration = sum(f[1] for f in self.frames)
        if loop:
            self.repeat = -1
        elif once:
            self.repeat = 1
        else:
            self.repeat = max(1, min(6, round(2100 / duration)))
        self.clock = time.monotonic()
        self.tick()

    def tick(self):
        if not self.frames:
            return
        if self.index == len(self.frames):
            self.index = 0
            if self.repeat > 0:
                self.repeat -= 1
                if not self.repeat:
                    self.stop()
                    self.finish()
                    return
        pix, delay = self.frames[self.index]
        self.present(pix)
        self.index += 1
        self.clock = max(self.clock, time.monotonic() - 0.02) + delay / 1000
        self.timer.start(max(12, round(1000 * (self.clock - time.monotonic()))))


def paint_sprite(painter, pix, center, baseline, width):
    ratio = width / max(pix.width(), pix.height())
    w, h = pix.width() * ratio, pix.height() * ratio
    painter.drawPixmap(
        QRectF(center - w / 2, baseline - h, w, h), pix, QRectF(pix.rect())
    )


class WindowView(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.image = QPixmap(str(ART / "window.png"))
        self.player = Player(self, self.set_frame, self.rest)
        self.current = "together"
        self.rest()

    def rest(self):
        desktop = self.window().desktop
        if not desktop.status:
            self.set_frame(poster(self.current, 400))
        elif (
            desktop.last and desktop.isVisible() and desktop.last == desktop.player.key
        ):
            self.set_frame(desktop.pix)
        elif desktop.pool:
            self.set_frame(desktop.still(desktop.last or desktop.pool[0]))
        else:
            self.set_frame(neutral(desktop.actor))

    def set_frame(self, pix):
        if hasattr(self, "pix") and self.pix.cacheKey() == pix.cacheKey():
            return
        self.pix = pix
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        p.drawPixmap(QRectF(0, 0, w, h), self.image, QRectF(self.image.rect()))
        width = min(h * 0.77, w * 0.385)
        desktop = self.window().desktop
        key = self.player.key or (
            desktop.last or next(iter(desktop.pool), "")
            if desktop.status
            else self.current
        )
        if MEDIA.get(key, {}).get("cast") != "双人":
            width *= 0.84
        p.setPen(Qt.NoPen)
        for i in range(7):
            a = width * (0.385 - 0.025 * i)
            b = h * (0.041 - 0.002 * i)
            p.setBrush(QColor(74, 38, 21, 13))
            p.drawEllipse(QRectF(w / 2 - a, h * 0.855 - b, 2 * a, 2 * b))
        paint_sprite(p, self.pix, w / 2, h * 0.88, width)
        p.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.window().windowHandle().startSystemMove()
