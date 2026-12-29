"""Copy curated source bytes exactly; generate reproducible manifest without computer paths."""

import json
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

from PIL import Image
from verify_pack import verify_catalog

HERE = Path(__file__).resolve().parent
OUT = HERE / "pack"
STATUS = HERE / "status"


def prepare(root):
    spec = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
    OUT.mkdir(exist_ok=True)
    STATUS.mkdir(exist_ok=True)

    def audit(row, folder=OUT):
        key, title, cast, name = row
        src = root / name
        dst = folder / (key + ".gif")
        if not src.is_file() or root not in src.resolve().parents:
            raise ValueError(name)
        digest = sha256(src.read_bytes()).hexdigest()
        if not dst.exists():
            shutil.copyfile(src, dst)
        if sha256(dst.read_bytes()).hexdigest() != digest:
            raise ValueError("此前打包的图片发生变化，请人工核对：" + name)
        with Image.open(dst) as im:
            if im.format != "GIF" or im.n_frames < 2 or "transparency" not in im.info:
                raise ValueError("动画缺少帧或透明度：" + name)
            frames = im.n_frames
            durations = []
            for i in range(frames):
                im.seek(i)
                im.load()
                durations.append(im.info.get("duration", 0))
        return {
            "key": key,
            "title": title,
            "search": Path(name).stem,
            "cast": cast,
            "frames": frames,
            "duration": sum(durations),
            "digest": digest,
            "size": dst.stat().st_size,
        }

    with ThreadPoolExecutor(max_workers=5) as pool:
        clips = list(pool.map(audit, spec["clips"]))
    status = [audit(row, STATUS) for row in spec["status_clips"]]
    catalog = {**spec, "clips": clips, "status_clips": status}
    verify_catalog(catalog)
    assert len(list(OUT.glob("*.gif"))) == len(clips)
    assert len(list(STATUS.glob("*.gif"))) == len(status)
    (OUT / "catalog.json").write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(
        "verified",
        len(clips),
        "album and",
        len(status),
        "status-only GIFs, total",
        sum(x["frames"] for x in clips + status),
        "frames",
        sum(x["size"] for x in clips + status),
        "bytes",
    )


if __name__ == "__main__":
    prepare(Path(sys.argv[1]).resolve())
