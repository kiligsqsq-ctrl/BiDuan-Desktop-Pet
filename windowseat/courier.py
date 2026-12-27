"""Event-driven ntfy transport. No subscriptions before explicit pairing."""

import json
import re
import time

from app_version import VERSION
from bond import Link
from PySide6.QtCore import QByteArray, QObject, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

GOOD_ID = re.compile("[A-Za-z0-9_-]{1,100}")


class Courier(QObject):
    changed = Signal()

    def __init__(self, link: Link, parent=None):
        super().__init__(parent)
        self.link = link
        self.net = QNetworkAccessManager(self)
        self.net.setAutoDeleteReplies(True)
        self.net.setRedirectPolicy(QNetworkRequest.ManualRedirectPolicy)
        self.base = ""
        self.note = "单机陪伴"
        self.failure = ""
        self.receive = None
        self.inflight = None
        self.leave = None
        self.online = False
        self.polling = False
        self.paused = False
        self.rx_at = 0
        self.tx_at = 0
        self.last_rx = 0
        self.buffer = bytearray()
        self.cursor = ""
        self.tx_errors = self.rx_errors = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(250)
        self.bind()

    def bind(self):
        root = (
            (self.link.state["relay"] + "/" + self.link.topic)
            if self.link.state
            else ""
        )
        if self.base == root:
            return
        self.close_io()
        self.base = root
        self.cursor = self.link.v.get("cursor:" + self.link.topic, "") if root else ""
        self.polling = False
        self.online = False
        self.paused = False
        self.rx_at = self.tx_at = 0
        self.tx_errors = self.rx_errors = 0
        self.failure = ""
        self.note = "连接中继中" if root else "单机陪伴"
        self.changed.emit()

    def close_io(self):
        for name in ("receive", "inflight"):
            task = getattr(self, name)
            if task is not None:
                setattr(self, name, None)
                task.abort()
        self.buffer.clear()

    def shutdown(self):
        self.timer.stop()
        self.close_io()
        if self.leave is not None:
            self.leave.abort()

    def retry(self):
        self.close_io()
        self.link.retry()
        self.failure = ""
        self.note = "正在重连"
        self.rx_at = self.tx_at = 0
        self.online = False
        self.changed.emit()
        self.tick()

    def pause(self, value):
        self.paused = value
        if not value:
            self.retry()
            return
        self.close_io()
        self.note = "已暂停联网"
        self.failure = ""
        self.online = False
        self.changed.emit()

    def break_pair(self):
        root = self.base
        headers = self.link.service_headers()
        token = self.link.end()
        self.bind()
        if token and not self.link.v.get("paused", False) and root:
            if headers:
                headers["X-Biduan-Leave"] = "1"
            self.leave = self._post(root, token, headers)
            self.leave.finished.connect(self._left)
        self.changed.emit()

    def _left(self):
        self.leave = None

    def request(self, url, seconds, headers=None):
        req = QNetworkRequest(QUrl(url))
        for name, value in (
            self.link.service_headers() if headers is None else headers
        ).items():
            req.setRawHeader(name.encode("ascii"), value.encode("ascii"))
        req.setTransferTimeout(seconds * 1000)
        req.setAttribute(
            QNetworkRequest.CacheLoadControlAttribute, QNetworkRequest.AlwaysNetwork
        )
        req.setAttribute(
            QNetworkRequest.CookieLoadControlAttribute, QNetworkRequest.Manual
        )
        req.setAttribute(
            QNetworkRequest.CookieSaveControlAttribute, QNetworkRequest.Manual
        )
        req.setRawHeader(b"User-Agent", f"BiDuan-Windows/{VERSION}".encode("ascii"))
        req.setRawHeader(b"Accept-Encoding", b"identity")
        req.setRawHeader(b"Cache-Control", b"no-cache")
        return req

    def _post(self, root, token, headers=None):
        req = self.request(root, 16, headers)
        req.setRawHeader(b"Content-Type", b"text/plain; charset=utf-8")
        req.setRawHeader(b"X-Firebase", b"no")
        reply = self.net.post(req, QByteArray(token.encode("ascii")))
        reply.setReadBufferSize(16384)
        return reply

    def tick(self):
        if not self.base or self.paused:
            return
        now = time.monotonic()
        if self.receive is None and now >= self.rx_at:
            self.subscribe()
        if self.inflight is None and now >= self.tx_at:
            nxt = self.link.next_packet()
            if nxt:
                ticket, token = nxt
                r = self._post(self.base, token)
                self.inflight = r
                r.finished.connect(lambda: self.posted(r, ticket))

    def error(self, reply, outbound):
        code = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)
        if outbound:
            self.tx_errors += 1
            attempt = self.tx_errors
        else:
            self.rx_errors += 1
            attempt = self.rx_errors
        delay = min(180, 2 ** min(8, attempt))
        if code == 429:
            delay = max(300, delay)
            why = "中继已限流，稍后自动重试"
        elif code == 409:
            why = "设备位置已占用，请取消并重新邀请"
            delay = 180
        elif code == 410:
            why = "连接已过期，请重新邀请"
            delay = 180
        elif code == 404 and self.link.state.get("side") and not self.link.paired:
            why = "正在等待邀请方上线"
        elif code in (401, 403):
            why = "中继拒绝访问，请核对地址"
            delay = 180
        elif reply.error() == QNetworkReply.SslHandshakeFailedError:
            why = "无法验证中继证书"
            delay = 45
        else:
            why = "网络中断，自动重连中"
        if outbound:
            self.tx_at = time.monotonic() + delay
            self.failure = why
        else:
            self.rx_at = time.monotonic() + delay
            self.note = why
            self.online = False
        self.changed.emit()

    def posted(self, reply, ticket):
        if self.inflight is not reply:
            return
        self.inflight = None
        try:
            ok = (
                reply.error() == QNetworkReply.NoError
                and reply.attribute(QNetworkRequest.HttpStatusCodeAttribute) == 200
                and json.loads(bytes(reply.readAll())).get("event") == "message"
            )
        except (ValueError, TypeError, AttributeError, RecursionError):
            ok = False
        if not ok:
            self.error(reply, True)
            return
        self.tx_errors = 0
        self.tx_at = time.monotonic() + 0.26
        self.failure = ""
        self.link.published(ticket)
        self.changed.emit()

    def subscribe(self):
        since = self.cursor or "all"
        path = self.base + "/json?since=" + since + ("&poll=1" if self.polling else "")
        self.buffer.clear()
        req = self.request(path, 16 if self.polling else 85)
        r = self.net.get(req)
        self.receive = r
        r.setReadBufferSize(65536)
        self.last_rx = time.monotonic()
        r.readyRead.connect(lambda: self.read(r))
        r.finished.connect(lambda: self.finished(r))
        if not self.polling:
            QTimer.singleShot(13000, self, lambda: self.ensure_stream(r))

    def ensure_stream(self, r):
        if (
            self.receive is r
            and not self.online
            and time.monotonic() - self.last_rx > 12
        ):
            self.polling = True
            self.receive = None
            r.abort()
            self.rx_at = 0

    def up(self):
        self.rx_errors = 0
        if not self.online:
            self.online = True
            self.note = "中继在线" if not self.polling else "兼容连接"
            self.changed.emit()

    def read(self, reply):
        if (
            self.receive is not reply
            or reply.attribute(QNetworkRequest.HttpStatusCodeAttribute) != 200
        ):
            return
        self.last_rx = time.monotonic()
        self.buffer.extend(bytes(reply.readAll()))
        while b"\n" in self.buffer:
            split = self.buffer.index(10)
            line = bytes(self.buffer[:split])
            del self.buffer[: split + 1]
            if len(line) > 12288:
                continue
            try:
                obj = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if not isinstance(obj, dict) or obj.get("topic") != self.link.topic:
                continue
            if obj.get("event") in ("open", "keepalive"):
                self.up()
            if obj.get("event") != "message":
                continue
            self.up()
            self.link.accept(obj.get("message"))
            if not self.link.state:
                self.bind()
                return
            cursor = obj.get("id")
            if isinstance(cursor, str) and GOOD_ID.fullmatch(cursor):
                self.cursor = cursor
                with self.link.db:
                    self.link.v.put("cursor:" + self.link.topic, cursor)
            if self.link.events:
                self.changed.emit()
            if self.receive is not reply:
                return
        if len(self.buffer) > 12288:
            reply.abort()

    def finished(self, r):
        if self.receive is not r:
            return
        self.read(r)
        if self.receive is not r:
            return
        self.receive = None
        if (
            r.error() != QNetworkReply.NoError
            or r.attribute(QNetworkRequest.HttpStatusCodeAttribute) != 200
        ):
            self.error(r, False)
            return
        if self.polling and not self.buffer.strip():
            self.up()
            self.rx_at = time.monotonic() + (5 if not self.link.paired else 8)
        else:
            self.polling = True
            self.online = False
            self.rx_at = time.monotonic() + 1
