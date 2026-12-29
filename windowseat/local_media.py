"""User-selected GIF folders are indexed by path, without copying files or opening them on startup."""

import hashlib
import os
from collections import deque
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Event, Thread

from motion import LABELS, check_local, poster, sequence
from PySide6.QtCore import QTimer

MAX_FILES = 50000


def scan_folders(roots, cancel):
    found = {}
    warnings = []
    for value in roots:
        root = Path(value)
        if not root.is_dir():
            warnings.append(root.name)
            continue

        def unreadable(_exc, name=root.name):
            warnings.append(name)

        for folder, dirs, files in os.walk(root, onerror=unreadable, followlinks=False):
            if cancel.is_set():
                return {}, []
            dirs[:] = sorted(
                d
                for d in dirs
                if not d.startswith(".")
                and not os.path.isjunction(os.path.join(folder, d))
            )
            for name in sorted(files):
                if not name.lower().endswith(".gif"):
                    continue
                path = Path(folder, name)
                if path.is_symlink():
                    continue
                key = (
                    "folder-"
                    + hashlib.sha256(os.fsencode(os.path.normcase(path))).hexdigest()
                )
                found[key] = path
                if len(found) >= MAX_FILES:
                    return found, ["limit"]
    return found, warnings


def scan_into(roots, cancel, queue):
    try:
        queue.put(scan_folders(roots, cancel))
    except (ValueError, OSError):
        queue.put(({}, ["unreadable"]))


class LocalMedia:
    def init_local(self):
        self.local_files = {}
        self.local_titles = {}
        self.external = {}
        self.failed_media = set()
        self.roots = self.v.get("folders", [])
        self.scan_cancel = Event()
        self.scan_timer = QTimer(self)
        self.scan_timer.setInterval(90)
        self.scan_timer.timeout.connect(self.finish_scan)
        self.copy_timer = QTimer(self)
        self.copy_timer.setInterval(12)
        self.copy_timer.timeout.connect(self.copy_next)
        self.pending_import = deque()
        self.import_count = 0
        self.load_local([])

    def start_scan(self, selected=False):
        self.scan_cancel.set()
        self.scan_cancel = Event()
        self.scan_results = SimpleQueue()
        self.scan_selected = selected
        self.scan_timer.start()
        self.folders_btn.setToolTip("正在整理文件夹")
        Thread(
            target=scan_into,
            args=(self.roots[:], self.scan_cancel, self.scan_results),
            name="LocalGifIndex",
            daemon=True,
        ).start()

    def finish_scan(self):
        try:
            files, warnings = self.scan_results.get_nowait()
        except Empty:
            return
        self.scan_timer.stop()
        if self.quitting:
            return
        self.external = files
        self.failed_media.clear()
        poster.cache_clear()
        sequence.cache_clear()
        self.folders_btn.setToolTip("添加或管理本机文件夹")
        if self.scan_selected:
            self.set_category("我的文件夹")
        elif self.folder in ("我的文件夹", "收藏") or self.term.text():
            self.filter_items()
        self.desktop.context = None
        self.desktop.rest()
        self.update_rotation_controls()
        self.refresh()
        if self.scan_selected or warnings:
            if "limit" in warnings:
                self.toast(f"已显示前 {MAX_FILES} 个文件")
            elif warnings:
                self.toast("部分文件夹暂时不可用，可在动作册刷新")
            else:
                self.toast(f"已找到 {len(files)} 个 GIF，仅在本机使用")

    def change_folders(self, roots):
        self.roots = list(dict.fromkeys(str(Path(root)) for root in roots))
        self.store("folders", self.roots)
        self.start_scan(True)

    def copy_gifs(self, paths):
        if self.copy_timer.isActive() or not paths:
            return
        if len(paths) > 100:
            self.toast("每次可复制 100 个。大批量请用「文件夹」")
            return
        self.pending_import.extend(paths)
        self.import_count = 0
        self.import_btn.setEnabled(False)
        self.copy_timer.start()

    def copy_next(self):
        self.import_count += self.load_local([self.pending_import.popleft()])
        if self.pending_import:
            self.import_btn.setText(f" 还剩 {len(self.pending_import)} 个")
            return
        self.copy_timer.stop()
        self.import_btn.setText(" 导入 GIF")
        self.import_btn.setEnabled(True)
        if self.tabs.currentIndex() == 1:
            self.set_category("本机导入")
        self.toast(
            f"新增 {self.import_count} 个，仅在本机使用"
            if self.import_count
            else "没有新增，请检查重复或格式"
        )

    def load_local(self, paths):
        entries = self.v.get("local", {})
        original = len(entries)
        folder = self.base / "own"
        if paths:
            folder.mkdir(parents=True, exist_ok=True)
        for item in paths:
            try:
                path = Path(item)
                info = check_local(path)
                if info.read().isNull():
                    continue
                raw = path.read_bytes()
                if len(raw) > 12 * 1024 * 1024:
                    continue
                key = "custom-" + hashlib.sha256(raw).hexdigest()
                target = folder / (key + ".gif")
                if not target.is_file():
                    with target.open("xb") as dest:
                        dest.write(raw)
                entries[key] = path.stem[:66]
                self.local_files[key] = target
                self.local_titles[key] = entries[key]
                self.failed_media.discard(key)
            except (OSError, ValueError):
                continue
        if paths:
            self.store("local", entries)
            return len(entries) - original
        for key, title in entries.items():
            f = folder / (key + ".gif")
            if f.is_file():
                self.local_files[key] = f
                self.local_titles[key] = title
        return len(entries) - original

    def media_path(self, key):
        return self.local_files.get(key) or self.external.get(key)

    def title_for(self, key):
        if key in LABELS:
            return LABELS[key]
        if key in self.local_titles:
            return self.local_titles[key]
        if key in self.external:
            return self.external[key].stem
        return "本机文件不可用"

    def available(self, key):
        if key in LABELS:
            return True
        path = self.media_path(key)
        return bool(key not in self.failed_media and path and path.is_file())

    def idle_key(self):
        key = self.v.get("pinned:" + str(self.who), "")
        return key if self.available(key) else ""

    def overrides(self):
        return {
            name: key
            for name, key in self.v.get("assign:" + str(self.who), {}).items()
            if self.available(key)
        }
