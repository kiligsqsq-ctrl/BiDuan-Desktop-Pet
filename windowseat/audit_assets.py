"""Local-only asset browser and colour index. Only reads the supplied GIFs."""

import argparse
import concurrent.futures
import json
import os
import re
from pathlib import Path

ROOT = Path(os.environ.get("BIDUAN_ASSET_ROOT", "originals")).expanduser().resolve()
BUILD = Path(__file__).resolve().parents[1] / "artifacts" / "station"
BUILD.mkdir(parents=True, exist_ok=True)
INDEX = BUILD / "index.json"


def inspect(pair):
    from PIL import Image

    i, path = pair
    try:
        with Image.open(path) as im:
            pal = im.getpalette()
            rose = gold = ink = 0
            counts = im.getcolors()
            if pal and counts:
                for n, j in counts:
                    if j == im.info.get("transparency"):
                        continue
                    r, g, b = pal[j * 3 : j * 3 + 3]
                    if r > 135 and r - g > 36 and b - g >= 10 and r - b > 8:
                        rose += n
                    if r > 145 and r - g > 50 and g - b > 35 and b < 142:
                        gold += n
                    ink += n
            return {
                "id": i,
                "file": path.relative_to(ROOT).as_posix(),
                "p": rose,
                "o": gold,
                "a": ink,
                "size": list(im.size),
                "transparent": "transparency" in im.info,
            }
    except (
        OSError,
        ValueError,
        SyntaxError,
        IndexError,
        Image.DecompressionBombError,
    ) as e:
        return {
            "id": i,
            "file": path.relative_to(ROOT).as_posix(),
            "bad": str(type(e)),
            "p": 0,
            "o": 0,
        }


def generate():
    files = [
        f
        for name in ("小粉猩", "原创动态表情包")
        for f in sorted((ROOT / name).rglob("*.gif"))
    ]
    if not files:
        raise SystemExit("未找到原始 GIF，请设置 BIDUAN_ASSET_ROOT 后重试。")
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        out = list(pool.map(inspect, enumerate(files)))
    INDEX.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print("assets", len(out), "bad", sum("bad" in row for row in out))


def show(files, args):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImageReader, QPixmap
    from PySide6.QtWidgets import (
        QApplication,
        QGridLayout,
        QLabel,
        QVBoxLayout,
        QWidget,
    )

    app = QApplication([])
    app.setApplicationName("Local asset review")
    view = QWidget()
    view.setStyleSheet(
        "QWidget{background:#e2ebeb; color:#201e26; font:12px 'Microsoft YaHei UI';}"
    )
    grid = QGridLayout(view)
    grid.setSpacing(2)
    for i, rec in enumerate(files):
        box = QVBoxLayout()
        box.setSpacing(0)
        q = QImageReader(str(ROOT / rec["file"]))
        total = q.imageCount()
        for _ in range(round(max(0, (total - 1)) * args.at)):
            q.read()
        img = QPixmap.fromImage(q.read())
        lab = QLabel()
        lab.setAlignment(Qt.AlignCenter)
        lab.setFixedSize(args.size, args.size - 8)
        lab.setPixmap(
            img.scaled(
                args.size - 3,
                args.size - 8,
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
        )
        box.addWidget(lab)
        title = QLabel(
            str(rec["id"]) + " " + Path(rec["file"]).stem.strip().split("_")[0][:5]
        )
        title.setAlignment(Qt.AlignCenter)
        title.setFixedWidth(args.size)
        box.addWidget(title)
        grid.addLayout(box, i // args.cols, i % args.cols)
    view.adjustSize()
    view.grab().save(str(BUILD / (args.name + ".png")))
    print("showing", len(files))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--index", action="store_true")
    p.add_argument("--kind", default="all")
    p.add_argument("--pattern", default=".")
    p.add_argument("--name", default="pick")
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--size", type=int, default=107)
    p.add_argument("--cols", type=int, default=10)
    p.add_argument("--count", type=int, default=100)
    p.add_argument("--at", type=float, default=0.35)
    p.add_argument("--ids", type=int, nargs="*")
    a = p.parse_args()
    if a.index:
        generate()
    else:
        matches = json.loads(INDEX.read_text(encoding="utf-8"))
        if a.ids:
            matches = [matches[i] for i in a.ids]
        else:
            if a.kind == "pink":
                matches = [x for x in matches if x["p"] >= 12900 and x["o"] <= 11000]
            if a.kind == "duo":
                matches = [x for x in matches if x["p"] >= 11900 and x["o"] >= 11000]
            matches = [x for x in matches if re.search(a.pattern, Path(x["file"]).stem)]
        print("matches", len(matches))
        show(matches[a.offset : a.offset + a.count], a)
