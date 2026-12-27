"""Wall-clock playback probe using only an isolated local profile, no relay."""

import sys
import tempfile
import time
from pathlib import Path

from main import Home, application
from PySide6.QtTest import QTest


def run(seconds):
    app = application()
    h = Home(Path(tempfile.mkdtemp(prefix="bd-loop-")), False, True)
    h.show()
    QTest.qWait(120)
    h.set_interval(seconds)
    h.choose_status("工作")
    d = h.desktop
    original = d.last
    start = time.monotonic()
    keys = [original]
    changed = 0
    gap = 0.0
    last_frame = d.pix.cacheKey()
    last_time = start
    print("start", seconds, original, flush=True)
    while time.monotonic() - start < seconds + 2:
        QTest.qWait(27)
        now = time.monotonic()
        if d.last != keys[-1]:
            keys.append(d.last)
            print("rotation", round(now - start, 3), "s", flush=True)
            assert seconds - 0.2 < now - start < seconds + 1
        assert d.player.timer.isActive() and d.player.key == d.last, (
            round(now - start, 3),
            d.player.key,
            d.last,
            d.status,
            d.idle.remainingTime(),
            d.player.index,
            len(d.player.frames),
            d.player.timer.remainingTime(),
            h.isVisible(),
            d.isVisible(),
            h.quiet,
            d.dragging,
            h.display(),
        )
        if d.pix.cacheKey() != last_frame:
            last_frame = d.pix.cacheKey()
            gap = max(gap, now - last_time)
            changed += 1
            last_time = now
        if now - start < seconds / 2:
            assert h.scenery.pix.cacheKey() == d.pix.cacheKey()
        elif h.isVisible():
            h.fold()
            print("folded at", round(now - start, 3), "s", d.isVisible(), flush=True)
    assert len(keys) == 2 and changed > seconds * 2 and gap < 1.5
    print("PASS", keys, "changes", changed, "longest interval", round(gap, 3), "s")
    h.shutdown()
    app.processEvents()


if __name__ == "__main__":
    run(int(sys.argv[1]) if len(sys.argv) > 1 else 60)
