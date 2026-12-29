"""Restore only catalogued original GIFs from a locally installed Windows release."""

import argparse
import hashlib
import json
import re
import winreg
from pathlib import Path

from app_version import APP_ID
from verify_pack import verify

DEST = Path(__file__).resolve().with_name("pack")


def installed_folder():
    key_name = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}_is1"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_name) as key:
        return Path(winreg.QueryValueEx(key, "InstallLocation")[0])


def checked_data(path, clip):
    if path.is_symlink() or not path.is_file() or path.stat().st_size != clip["size"]:
        raise ValueError(f"{path.name} 文件缺失或大小不匹配")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != clip["digest"]:
        raise ValueError(f"{path.name} 内容不匹配")
    return data


def restore(folder, destination=DEST):
    catalog = json.loads((destination / "catalog.json").read_text(encoding="utf-8"))
    missing = []
    for field, name, target in (
        ("clips", "pack", destination),
        ("status_clips", "status", destination.parent / "status"),
    ):
        if target.is_symlink() or target.is_junction():
            raise ValueError("目标素材目录不能是链接")
        for clip in catalog[field]:
            key = clip["key"]
            if not re.fullmatch(r"[a-zA-Z0-9_-]+", key):
                raise ValueError("动作编号不正确")
            dst = target / (key + ".gif")
            if dst.exists() or dst.is_symlink():
                checked_data(dst, clip)
            else:
                src = folder / "_internal" / name / dst.name
                checked_data(src, clip)
                missing.append((src, dst, clip))
    for src, dst, clip in missing:
        data = checked_data(src, clip)
        dst.parent.mkdir(exist_ok=True)
        with dst.open("xb") as stream:
            stream.write(data)
    return len(missing)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="从本机正式安装版恢复源码所需的原始 GIF"
    )
    parser.add_argument(
        "folder", nargs="?", type=Path, help="程序安装目录，默认从注册表定位"
    )
    args = parser.parse_args()
    try:
        count = restore(args.folder or installed_folder())
        verify(DEST, False)
    except (OSError, ValueError, KeyError) as exc:
        raise SystemExit(f"请检查已安装的版本及动作清单：{exc}") from exc
    print(f"已补齐 {count} 个原始 GIF，未覆盖现有文件。")
