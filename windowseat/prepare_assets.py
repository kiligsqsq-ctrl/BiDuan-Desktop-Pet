"""Copy curated source bytes exactly; generate reproducible manifest without computer paths."""

import json
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
OUT = HERE / "pack"


def prepare(root):
    spec = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
    OUT.mkdir(exist_ok=True)

    def audit(row):
        key, title, cast, name = row
        src = root / name
        dst = OUT / (key + ".gif")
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
    keys = {c["key"] for c in clips}
    assert len(clips) == len(keys) == len({c["digest"] for c in clips}) == 520
    assert all(pool for role in ("orange", "pink") for pool in spec[role].values())
    assert all(
        set(v) <= keys
        for role in ("orange", "pink", "themes")
        for v in spec[role].values()
    )
    assert len(list(OUT.glob("*.gif"))) == len(keys)
    (OUT / "catalog.json").write_text(
        json.dumps({**spec, "clips": clips}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(
        "verified",
        len(keys),
        "files",
        len({x["digest"] for x in clips}),
        "distinct",
        sum(x["frames"] for x in clips),
        "frames",
        sum(x["size"] for x in clips),
        "bytes",
    )


if __name__ == "__main__":
    prepare(Path(sys.argv[1]).resolve())
