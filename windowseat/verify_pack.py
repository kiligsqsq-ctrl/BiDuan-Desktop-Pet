"""Verify the bundled non-editable source GIF catalogue and exclude draft art."""

import json
import sys
from hashlib import sha256
from pathlib import Path


def verify(pack, release):
    data = json.loads((pack / "catalog.json").read_text(encoding="utf-8"))
    items = data["clips"]
    keys = {i["key"] for i in items}
    assert len(items) == len(keys) == len({i["digest"] for i in items}) == 520
    assert sum(i["frames"] for i in items) == 9995
    assert len({i["title"] for i in items}) == 520
    assert len({i["search"].strip() for i in items}) == 520
    assert all(i["search"] and i["frames"] >= 2 for i in items)
    assert all(
        set(pool) <= keys
        for group in ("orange", "pink", "themes")
        for pool in data[group].values()
    )
    assert set(data["orange"]) == set(data["pink"])
    assert len(data["orange"]) == 11
    for role, actor in (("orange", "小福猩"), ("pink", "小粉猩")):
        allowed = {i["key"] for i in items if i["cast"] in (actor, "双人")}
        assert all(
            pool and set(pool) <= allowed and len(pool) == len(set(pool))
            for pool in data[role].values()
        )
    assert len(list(pack.iterdir())) == len(items) + 1
    for row in items:
        f = pack / (row["key"] + ".gif")
        if sha256(f.read_bytes()).hexdigest() != row["digest"]:
            raise ValueError(f.name)
    if release:
        base = pack.parent
        assert {a.name for a in (base / "art").iterdir()} == {
            "window.png",
            "couple.ico",
            "icons-more.json",
        }
        assert not list(base.rglob("embrace.png")) and not list(base.rglob("rose.png"))
        assert (base / "assets" / "branding" / "icons.json").exists()
        assert list(base.rglob("qschannelbackend.dll"))
        assert list(base.rglob("_cffi_backend*.pyd")), "PyNaCl needs the CFFI extension"
        assert (base / "guide.pdf").read_bytes()[:5] == b"%PDF-"
        assert (
            (base / "relay.txt")
            .read_text(encoding="utf-8")
            .strip()
            .startswith("https://")
        )
    print(
        "verified",
        len(items),
        "original GIFs, total",
        sum(i["frames"] for i in items),
        "frames",
    )


if __name__ == "__main__":
    verify(Path(sys.argv[1]), "--release" in sys.argv)
