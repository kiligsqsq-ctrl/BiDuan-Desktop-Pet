"""Verify the bundled non-editable source GIF catalogue and exclude draft art."""

import json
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
        len(items),
        "original GIFs, total",
        sum(i["frames"] for i in items),
        "frames",
    )


if __name__ == "__main__":
    if sys.argv[1] == "--icon":
        verify_windows_icon(sys.argv[2])
    else:
        verify(Path(sys.argv[1]), "--release" in sys.argv)
