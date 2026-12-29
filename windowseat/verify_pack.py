"""Verify the bundled non-editable source GIF catalogue and exclude draft art."""

import json
import re
import struct
import sys
from hashlib import sha256
from pathlib import Path

ICON = Path("assets", "branding", "biduan-window.ico")
SOURCE_ICON = Path(__file__).resolve().parents[1] / ICON


def verify_windows_icon(executable):
    """Compare the first Windows icon group to the ICO, including every DPI."""
    import pefile  # Installed with PyInstaller on Windows; not a runtime dependency.

    source = SOURCE_ICON.read_bytes()
    with pefile.PE(str(executable), fast_load=True) as pe:
        pe.parse_data_directories(
            directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]]
        )
        entries = {
            item.id: item.directory for item in pe.DIRECTORY_ENTRY_RESOURCE.entries
        }

        def contents(entry):
            data = entry.directory.entries[0].data.struct
            return pe.get_data(data.OffsetToData, data.Size)

        # RT_GROUP_ICON uses a 16-bit RT_ICON id in place of each ICO file offset.
        group = contents(entries[14].entries[0])
        frames = {entry.id: entry for entry in entries[3].entries}
        if group[:6] != source[:6]:
            raise ValueError(f"{executable}: incorrect main icon group")
        for i in range(struct.unpack_from("<H", source, 4)[0]):
            src, dst = 6 + 16 * i, 6 + 14 * i
            length, offset = struct.unpack_from("<II", source, src + 8)
            index = struct.unpack_from("<H", group, dst + 12)[0]
            expected = source[offset : offset + length]
            same_format = source[src : src + 12] == group[dst : dst + 12]
            if not same_format or expected != contents(frames[index]):
                raise ValueError(f"{executable}: unexpected icon frame {i}")
    print(f"Verified Windows icon in {Path(executable).name}")


def verify_catalog(data):
    items = data["clips"]
    keys = {i["key"] for i in items}
    assert len(items) == len(keys) == 520
    assert sum(i["frames"] for i in items) == 9995
    combined = items + data["status_clips"]
    for field in ("key", "digest", "title", "search"):
        assert len({i[field].strip() for i in combined}) == len(combined), field
    assert all(i["search"] and i["frames"] >= 2 for i in combined)
    assert all(re.fullmatch(r"[a-zA-Z0-9_-]+", i["key"]) for i in combined)
    assert all(set(pool) <= keys for pool in data["themes"].values())
    assert list(data["orange"]) == list(data["pink"])
    assert len(data["orange"]) == 11
    assigned = set()
    for role, actor in (("orange", "小福猩"), ("pink", "小粉猩")):
        allowed = {i["key"] for i in combined if i["cast"] in (actor, "双人")}
        seen = set()
        for name, pool in data[role].items():
            assert set(pool) <= allowed and not seen.intersection(pool), (actor, name)
            assert len(set(pool)) == len(pool), (actor, name)
            seen.update(pool)
        assigned.update(seen)
    assert assigned - keys == {i["key"] for i in data["status_clips"]}


def verify(pack, release):
    data = json.loads((pack / "catalog.json").read_text(encoding="utf-8"))
    verify_catalog(data)
    spec = json.loads(Path(__file__).with_name("sources.json").read_text("utf-8"))
    for group in ("orange", "pink", "themes"):
        assert data[group] == spec[group], f"Stale {group} in catalog.json"
    for field, folder in (("clips", pack), ("status_clips", pack.parent / "status")):
        assert [
            (i["key"], i["title"], i["cast"], i["search"]) for i in data[field]
        ] == [(k, t, c, Path(p).stem) for k, t, c, p in spec[field]], field
        assert len(list(folder.iterdir())) == len(data[field]) + int(folder == pack)
        for row in data[field]:
            f = folder / (row["key"] + ".gif")
            if sha256(f.read_bytes()).hexdigest() != row["digest"]:
                raise ValueError(f.name)
    if release:
        base = pack.parent
        assert {a.name for a in (base / "art").iterdir()} == {
            "window.png",
            "icons-more.json",
        }
        assert not list(base.rglob("embrace.png")) and not list(base.rglob("rose.png"))
        assert (base / "assets" / "branding" / "icons.json").exists()
        assert (base / ICON).read_bytes() == SOURCE_ICON.read_bytes()
        verify_windows_icon(base.parent / "BiDuanWindow.exe")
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
        len(data["clips"]),
        "album and",
        len(data["status_clips"]),
        "status-only GIFs, total",
        sum(i["frames"] for i in data["clips"] + data["status_clips"]),
        "frames",
    )


if __name__ == "__main__":
    if sys.argv[1] == "--icon":
        verify_windows_icon(sys.argv[2])
    else:
        verify(Path(sys.argv[1]), "--release" in sys.argv)
