"""Build the separate, offline, searchable action index using the app's own thumbnails."""

from collections import defaultdict
from io import BytesIO
from pathlib import Path

from motion import CLIPS, PINK, POOL, THEMES, poster
from PySide6.QtCore import QBuffer
from PySide6.QtWidgets import QApplication
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "release" / "彼端520动作图鉴_1.1.0.pdf"
W, H = 828, 1110
INK = "#352d43"
MUTED = "#685f70"
ACCENTS = {"双人": "#aa3655", "小福猩": "#97501c", "小粉猩": "#9d346d"}
TONES = {"双人": "#f9e3e7", "小福猩": "#fbead6", "小粉猩": "#f9e5f1"}
TINTS = ["#faf0ee", "#f0f5f2", "#f7eff6", "#f7f4e9", "#eff2f8", "#f4eff9"]


def groups():
    topics = defaultdict(list)
    for group in [POOL, PINK, THEMES]:
        for tag, keys in group.items():
            for key in keys:
                if tag not in topics[key]:
                    topics[key].append(tag)
    order = list(POOL) + list(THEMES) + ["日常互动"]
    pages = []
    for cast in ACCENTS:
        keys = [key for key, clip in CLIPS.items() if clip["cast"] == cast]
        keys.sort(
            key=lambda k: (
                order.index((topics[k] or ["日常互动"])[0]),
                CLIPS[k]["title"],
            )
        )
        size = 16 if cast == "小粉猩" else 42
        n = (len(keys) + size - 1) // size
        for i in range(n):
            batch = keys[i * len(keys) // n : (i + 1) * len(keys) // n]
            pages.append((cast, i + 1, n, batch))
    return pages, topics


def make():
    app = QApplication.instance() or QApplication([])
    for key, name in (("normal", "msyh"), ("bold", "msyhbd")):
        pdfmetrics.registerFont(TTFont(key, "C:/Windows/Fonts/" + name + ".ttc"))
    pdf = Canvas(str(OUT), pagesize=(W, H), pageCompression=1)
    pdf.setTitle("彼端 520 动作图鉴 | 窗边 1.1.0")
    pdf.setAuthor("彼端")
    pages, topics = groups()

    def ink(x, y, txt, size, color=INK, bold=False, width=0, center=False):
        face = "bold" if bold else "normal"
        measure = pdfmetrics.stringWidth(txt, face, size)
        if width and measure > width:
            size *= width / measure
            measure = width
        if center:
            x -= measure / 2
        assert size > 7 and x >= 20 and x + measure < W - 20, (txt, x, measure, size)
        pdf.setFillColor(HexColor(color))
        pdf.setFont(face, size)
        pdf.drawString(x, H - y, txt)

    def back(x, top, w, h, color, rounding=10):
        pdf.setFillColor(HexColor(color))
        pdf.roundRect(x, H - top - h, w, h, rounding, fill=1, stroke=0)

    seen = set()
    for page, (cast, number, total, keys) in enumerate(pages, 1):
        if number == 1:
            pdf.bookmarkPage(cast)
            pdf.addOutlineEntry(cast, cast, level=0)
        back(0, 0, W, H, "#fffcfa", 0)
        ink(34, 40, "彼端  ·  窗边     /     520 动作图鉴", 15, ACCENTS[cast], True)
        for i, target in enumerate(ACCENTS):
            x = 462 + i * 112
            back(x, 20, 105, 30, TONES[target] if target == cast else "#f5f2f1", 7)
            count = sum(row["cast"] == target for row in CLIPS.values())
            ink(
                x + 52.5,
                40,
                f"{target}  {count}",
                12,
                ACCENTS[target] if target == cast else MUTED,
                True,
                center=True,
            )
            pdf.linkRect(
                "", target, (x, H - 50, x + 105, H - 20), relative=0, thickness=0
            )
        ink(
            34,
            86,
            {
                "双人": "两个人的日常",
                "小福猩": "小福猩的日常",
                "小粉猩": "小粉猩的日常",
            }[cast],
            24,
            INK,
            True,
        )
        ink(690, 84, f"分册  {number:02d} / {total:02d}", 13, MUTED)
        ink(
            34,
            113,
            "在动作册搜索标题或下方的原文件名。点击顶部角色可跳转到相应分册。",
            12,
            MUTED,
        )
        compact = cast != "小粉猩"
        cols = 6 if compact else 4
        cell = 762 / cols
        stride = 132 if compact else 218
        square = 80 if compact else 144
        for i, key in enumerate(keys):
            assert key not in seen
            seen.add(key)
            row = CLIPS[key]
            x = 33 + (i % cols + 0.5) * cell
            top = 132 + stride * (i // cols)
            back(
                x - cell / 2 + 4,
                top,
                cell - 8,
                square + 4,
                TINTS[(i + (i // cols)) % len(TINTS)],
                8,
            )
            buffer = QBuffer()
            buffer.open(QBuffer.WriteOnly)
            assert poster(key, 2 * square).save(buffer, "PNG")
            pic = ImageReader(BytesIO(bytes(buffer.data())))
            pdf.drawImage(
                pic,
                x - square / 2,
                H - top - square - 2,
                square,
                square,
                preserveAspectRatio=True,
                mask="auto",
            )
            ink(
                x,
                top + square + 19,
                row["title"],
                12 if compact else 16,
                INK,
                True,
                cell - 6,
                True,
            )
            ink(
                x,
                top + square + (32 if compact else 37),
                row["search"].strip(),
                9.2 if compact else 11,
                MUTED,
                False,
                cell - 6,
                True,
            )
            if not compact:
                ink(
                    x,
                    top + square + 55,
                    " · ".join(topics[key][:3]) or "日常互动",
                    10,
                    ACCENTS[cast],
                    False,
                    cell - 6,
                    True,
                )
        back(34, 1057, 760, 1, "#e7dce0", 0)
        ink(
            34,
            1085,
            "1.1.0    /    520 段原片    ·    9,995 帧    /    图中为动图预览帧",
            11,
            MUTED,
        )
        ink(695, 1085, f"第  {page:02d}  /  {len(pages):02d}  页", 11, MUTED)
        pdf.showPage()
    assert len(seen) == 520
    pdf.save()
    print(len(pages), "pages", len(seen), "originals", OUT.stat().st_size, "bytes")
    app.processEvents()


if __name__ == "__main__":
    make()
