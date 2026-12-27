"""Read-only inventory of user-supplied GIFs for release curation, not shipped."""

import json
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from io import BytesIO

from audit_assets import BUILD, ROOT
from PIL import Image, ImageChops, ImageStat

REPORT = BUILD / "review-520.json"


def inspect(item):
    idx, path = item
    row = {"id": idx, "file": path.relative_to(ROOT).as_posix()}
    try:
        raw = path.read_bytes()
        row.update(digest=sha256(raw).hexdigest(), size=len(raw))
        with Image.open(BytesIO(raw)) as im:
            row.update(
                frames=im.n_frames,
                w=im.width,
                h=im.height,
                trans="transparency" in im.info,
            )
            if (
                not row["trans"]
                or im.n_frames < 2
                or max(im.size) > 500
                or im.n_frames > 150
            ):
                return row
            ink, orange, pink, contact, corner, jumps, centers = (
                [],
                [],
                [],
                [],
                [],
                [],
                [],
            )
            previous = None
            checks = sorted(
                {
                    0,
                    im.n_frames // 4,
                    im.n_frames // 2,
                    3 * im.n_frames // 4,
                    im.n_frames - 1,
                }
            )
            for n in checks:
                im.seek(n)
                rgba = im.convert("RGBA")
                a = rgba.getchannel("A")
                box = a.getbbox()
                if not box:
                    ink.append(0)
                    continue
                centers.append((box[0] + box[2]) / (im.width * 2))
                contact.append(
                    sum(
                        (
                            box[0] == 0,
                            box[1] == 0,
                            box[2] == im.width,
                            box[3] == im.height,
                        )
                    )
                )
                mask = a.resize((36, 36), Image.Resampling.NEAREST)
                r, g, b, alpha = rgba.resize((36, 36), Image.Resampling.NEAREST).split()
                samples = list(
                    zip(r.tobytes(), g.tobytes(), b.tobytes(), alpha.tobytes())
                )
                ink.append(sum(v > 100 for _, _, _, v in samples))
                orange.append(
                    sum(
                        v > 100
                        and red > 145
                        and red - gr > 50
                        and gr - bl > 35
                        and bl < 142
                        for red, gr, bl, v in samples
                    )
                )
                pink.append(
                    sum(
                        v > 100
                        and red > 135
                        and red - gr > 36
                        and bl - gr >= 10
                        and red - bl > 8
                        for red, gr, bl, v in samples
                    )
                )
                corner.append(sum(samples[i][-1] > 100 for i in [0, 35, 1260, 1295]))
                if previous is not None:
                    jumps.append(
                        round(
                            ImageStat.Stat(ImageChops.difference(mask, previous)).mean[
                                0
                            ],
                            1,
                        )
                    )
                previous = mask
            if len(centers) == len(checks):
                row.update(
                    ink=min(ink),
                    area=max(ink),
                    pink=max(pink),
                    orange=max(orange),
                    contact=max(contact),
                    corner=max(corner),
                    motion=max(jumps),
                    shift=round(max(abs(v - 0.5) for v in centers), 3),
                )
    except (
        ValueError,
        TypeError,
        SyntaxError,
        IndexError,
        OSError,
        Image.DecompressionBombError,
    ) as error:
        row["error"] = type(error).__name__
    return row


if __name__ == "__main__":
    files = [
        f
        for name in ("小粉猩", "原创动态表情包", "二创表情包")
        for f in sorted((ROOT / name).rglob("*.gif"))
    ]
    if not files:
        raise SystemExit("未找到原始 GIF，请设置 BIDUAN_ASSET_ROOT 后重试。")
    result = []
    with ProcessPoolExecutor(max_workers=5) as pool:
        for i, row in enumerate(pool.map(inspect, enumerate(files), chunksize=12), 1):
            result.append(row)
            if i % 1000 == 0:
                print(i, "/", len(files), flush=True)
    REPORT.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    print(
        "Total",
        len(result),
        "distinct",
        len({x.get("digest") for x in result}),
        "transparent",
        sum(bool(x.get("trans")) for x in result),
        "errors",
        sum("error" in x for x in result),
    )
