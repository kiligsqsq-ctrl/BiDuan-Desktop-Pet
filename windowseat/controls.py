"""Shared widgets, styled for the small Windows panel."""

from motion import INK, LABELS, icon, poster
from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)


def layout(parent, kind=QVBoxLayout, space=0, pad=(0, 0, 0, 0)):
    row = kind(parent)
    row.setSpacing(space)
    row.setContentsMargins(*pad)
    return row


def strip(parent, space=8):
    h = QHBoxLayout()
    h.setSpacing(space)
    parent.addLayout(h)
    return h


def rule(root):
    line = QFrame()
    line.setObjectName("rule")
    line.setFixedHeight(1)
    root.addWidget(line)


def label(text="", style="", wrap=False):
    item = QLabel()
    item.setTextFormat(Qt.PlainText)
    item.setObjectName(style)
    item.setText(text)
    item.setWordWrap(wrap)
    return item


def button(text, fn=None, glyph="", style="", tip="", tint=INK):
    item = QPushButton(text)
    item.setObjectName(style)
    item.setCursor(Qt.PointingHandCursor)
    if fn:
        item.clicked.connect(lambda checked=False: fn())
    if glyph:
        item.setIcon(icon(glyph, tint))
        item.setIconSize(QSize(17, 17))
    if tip:
        item.setToolTip(tip)
    item.setAccessibleName(text.strip() or tip)
    return item


def action_menu(btn, items, choose):
    menu = QMenu(btn)
    for title, value in items:
        item = menu.addAction(title)
        item.triggered.connect(lambda checked=False, x=value: choose(x))
    menu.exec(btn.mapToGlobal(QPoint(0, btn.height() + 2)))
    menu.deleteLater()


def tile(key, tone, fn, size=61, *, title="", path=None):
    item = QToolButton()
    item.setObjectName("tile")
    item.setProperty("tone", str(tone % 5))
    item.setCheckable(True)
    item.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
    name = title or LABELS[key]
    try:
        item.setIcon(QIcon(poster(key, path=path)))
    except (OSError, ValueError):
        item.setIcon(icon("image"))
        name = "文件不可用"
        item.setEnabled(False)
    item.setIconSize(QSize(size, size))
    item.setText(
        item.fontMetrics()
        .elidedText(name, Qt.ElideRight, max(87, size + 27))
        .replace("&", "&&")
    )
    item.setToolTip(name)
    item.setAccessibleName(name)
    item.setCursor(Qt.PointingHandCursor)
    item.setFixedHeight(size + 39)
    item.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    item.clicked.connect(lambda _: fn(key))
    return item


class Header(QWidget):
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.window().windowHandle().startSystemMove()


class NoteBox(QPlainTextEdit):
    def __init__(self):
        super().__init__()
        self.setPlaceholderText("留一句话，忙完再看…")
        self.setAccessibleName("写给对方的纸条")
        self.setFixedHeight(84)
        self.setTabChangesFocus(True)
