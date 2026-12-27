"""Opt-in short integration exercise. Never touches an installed profile."""

import sys
import tempfile
import time
from pathlib import Path

from bond import DEFAULT_RELAY, Link
from courier import Courier
from PySide6.QtCore import QCoreApplication, QEventLoop
from vault import Vault


def exercise(url, local=False):
    app = QCoreApplication.instance() or QCoreApplication([])
    folder = Path(tempfile.mkdtemp(prefix="bd-pair-"))
    a, b = [
        Link(Vault(folder / (x + ".db")), {"hug", "wave"}, {"工作"}) for x in ("a", "b")
    ]
    a.start("测试甲", 0, url, local=local)
    b.start("测试乙", 1, url, a.code, local=local)
    one, two = Courier(a), Courier(b)

    def wait(label, predicate, seconds=38):
        start = time.monotonic()
        while not predicate() and time.monotonic() - start < seconds:
            app.processEvents(QEventLoop.AllEvents, 20)
            time.sleep(0.015)
        print(
            label,
            bool(predicate()),
            round(time.monotonic() - start, 1),
            one.note,
            one.failure,
            two.note,
            two.failure,
            flush=True,
        )
        if not predicate():
            raise AssertionError(label)

    try:
        wait("key exchange", lambda: a.box and b.box)
        assert a.fingerprint == b.fingerprint
        a.confirm()
        b.confirm()
        wait("paired", lambda: a.paired and b.paired)
        wait("ready", lambda: a.state["peer_ready"] and b.state["peer_ready"])
        ident = a.send("hug", "虚构测试甲")
        wait(
            "message and ACK", lambda: a.v.letter(a.room, ident)["state"] == "received"
        )
        assert b.v.letter(b.room, ident)["body"] == "虚构测试甲"
        two.pause(True)
        msg = b.send("wave", "测试乙", ident)
        assert not a.v.letter(a.room, msg)
        two.pause(False)
        wait(
            "reconnect and reply",
            lambda: b.v.letter(b.room, msg)["state"] == "received",
        )
        assert a.v.count(a.room) == 1 and b.v.count(b.room) == 1
        a.share("工作", time.time() + 900)
        wait("status", lambda: b.state["remote"] == "工作")
        one.break_pair()
        wait("unlink", lambda: not b.state)
    finally:
        one.shutdown()
        two.shutdown()
        for lk in (a, b):
            lk.v.close()


if __name__ == "__main__":
    if sys.argv[1:] != ["--approved-synthetic-public-test"]:
        raise SystemExit("External network test disabled")
    exercise(DEFAULT_RELAY)
