"""Compare corresponding poses across candidate GIFs. No exported or edited art."""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from audit_assets import BUILD, ROOT
from PIL import Image, ImageChops, ImageStat

spec = json.loads(Path(__file__).with_name("sources.json").read_text(encoding="utf-8"))
report = json.loads((BUILD / "review-520.json").read_text(encoding="utf-8"))
lookup = {it["file"]: it["id"] for it in report}


def signature(idx):
    with Image.open(ROOT / report[idx]["file"]) as im:
        result = []
        for frac in [0, 0.28, 0.56, 0.84, 1]:
            im.seek(int(frac * (im.n_frames - 1)))
            pix = im.convert("RGBA").resize((10, 10), Image.Resampling.BOX)
            result.append(
                tuple(
                    v
                    for px in pix.get_flattened_data()
                    for v in (px[3], px[1] * px[3] // 255, px[2] * px[3] // 255)
                )
            )
        return bytes(sum(result, ()))


indices = [lookup[path] for _, _, _, path in spec["clips"]]
extra = list(map(int, sys.argv[1:]))
with ThreadPoolExecutor(max_workers=4) as executor:
    signals = list(executor.map(signature, indices + extra))
images = [Image.frombytes("L", (300, 5), s) for s in signals]
rows = []
for i in range(len(indices), len(images)):
    prior = [
        (sum(ImageStat.Stat(ImageChops.difference(images[i], images[j])).mean), j)
        for j in range(i)
    ]
    closest, j = min(prior)
    rows.append((round(closest, 2), extra[i - len(indices)], (indices + extra)[j]))
print(sorted(rows)[:50])
