"""Run one real-time rotation for all supported intervals without public traffic."""

import tempfile
import time
from pathlib import Path

from main import Home, application
from PySide6.QtCore import QEventLoop, Qt, QTimer


def verify():
    app = application()
    base = Path(tempfile.mkdtemp(prefix="bd-intervals-"))
    loop = QEventLoop()
    active = {}
    failures = []
    windows = []
    for i, seconds in enumerate((10, 30, 60, 300)):
        h = Home(base / str(seconds), False, True)
        windows.append(h)
        h.show()
        h.set_role(i % 2)
        h.set_interval(seconds)
        h.choose_status(("工作", "吃饭", "开心", "睡觉")[i])
        d = h.desktop
        d.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        start = time.monotonic()
        active[seconds] = {
            "home": h,
            "start": start,
            "last": d.last,
            "key": d.pix.cacheKey(),
            "time": start,
            "worst": 0,
            "frames": 0,
            "rotate": None,
        }

    def sample():
        now = time.monotonic()
        for seconds, row in tuple(active.items()):
            h = row["home"]
            d = h.desktop
            elapsed = now - row["start"]
            if elapsed > seconds / 2 and h.isVisible():
                h.fold()
            if d.pix.cacheKey() != row["key"]:
                row["key"] = d.pix.cacheKey()
                row["frames"] += 1
                row["worst"] = max(row["worst"], now - row["time"])
                row["time"] = now
            if row["last"] != d.last and row["rotate"] is None:
                row["rotate"] = round(elapsed, 3)
            if (
                not d.player.timer.isActive()
                or d.last != d.player.key
                or d.player.repeat != -1
            ):
                failures.append(
                    (seconds, round(elapsed, 3), d.player.key, d.last, d.isVisible())
                )
                del active[seconds]
                continue
            if elapsed > seconds + 1.5:
                print(
                    seconds,
                    "s:",
                    row["last"],
                    "to",
                    d.last,
                    "at",
                    row["rotate"],
                    "changes",
                    row["frames"],
                    "max observed interval",
                    round(row["worst"], 3),
                    flush=True,
                )
                if (
                    not row["rotate"]
                    or abs(row["rotate"] - seconds) > 1.0
                    or row["frames"] < seconds * 2
                    or now - row["time"] > 1.5
                    or row["worst"] > 1.5
                ):
                    failures.append(
                        (seconds, row["rotate"], row["frames"], row["worst"])
                    )
                del active[seconds]
                d.hide()
        if not active:
            loop.quit()

    timer = QTimer()
    timer.timeout.connect(sample)
    timer.start(24)
    loop.exec()
    timer.stop()
    for window in windows:
        window.shutdown()
    app.processEvents()
    if failures:
        raise AssertionError(failures)
    print("PASS all four real-time intervals, both actors and folded windows")


if __name__ == "__main__":
    verify()
