"""Searchable catalogue of the actual assets. Preview never transmits."""

import random

from controls import action_menu, button, label, rule, strip, tile
from motion import (
    CLIPS,
    COMMON,
    DUOS,
    MEDIA,
    MUTED,
    ORANGE,
    PINK_SET,
    POOL,
    ROLE,
    ROSE,
    THEMES,
    icon,
    original,
    poster,
)
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QIcon, QMovie
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QLineEdit,
    QMenu,
    QScrollArea,
    QSpinBox,
    QWidget,
)

PAGE_SIZE = 25


class Album:
    def library_page(self):
        main = self.page()
        row = strip(main)
        row.addWidget(label("动作册", "title"))
        row.addStretch()
        self.import_btn = button(" 导入 GIF", self.import_gifs, "plus", "light")
        row.addWidget(self.import_btn)
        self.folders_btn = button(
            " 文件夹", self.folders_menu, "images", "light", "添加或管理本机文件夹"
        )
        row.addWidget(self.folders_btn)
        self.shuffle = button(" 随机看看", self.random_key, "shuffle", "light")
        row.addWidget(self.shuffle)
        bar = strip(main)
        self.term = QLineEdit()
        self.term.setMaxLength(30)
        self.term.setPlaceholderText("搜动作、主题或文件名")
        self.term.setAccessibleName("查找动作")
        self.term.setClearButtonEnabled(True)
        self.term.addAction(icon("search", MUTED), QLineEdit.LeadingPosition)
        self.term.textChanged.connect(self.filter_items)
        bar.addWidget(self.term, 1)
        self.group = button("精选", self.categories, "chevron-down", "field")
        self.group.setLayoutDirection(Qt.RightToLeft)
        self.group.setFixedWidth(128)
        bar.addWidget(self.group)
        self.found = label("", "description")
        pager = strip(main)
        self.all_clips = button(
            f"全部 {len(CLIPS)} 个",
            lambda: self.set_category("全部原片"),
            "images",
            "link",
            "全部原片",
            ROSE,
        )
        self.stars_shortcut = button(
            "", lambda: self.set_category("收藏"), "star", "mini", "查看收藏"
        )
        self.recent_shortcut = button(
            "", lambda: self.set_category("最近使用"), "clock", "mini", "最近使用"
        )
        for w in (self.all_clips, self.stars_shortcut, self.recent_shortcut):
            pager.addWidget(w)
        for w in (self.stars_shortcut, self.recent_shortcut):
            w.setFixedSize(30, 30)
        pager.addStretch()
        pager.addWidget(self.found)
        self.restore_rotation = button(
            "", self.restore_status_defaults, "rotate-ccw", "mini", "恢复全部轮换动作"
        )
        self.restore_rotation.setFixedSize(30, 30)
        pager.addWidget(self.restore_rotation)
        self.prev_page = button(
            "",
            lambda: self.page_to(self.page_index - 1),
            "chevron-left",
            "step",
            "上一页",
        )
        self.next_page = button(
            "",
            lambda: self.page_to(self.page_index + 1),
            "chevron-right",
            "step",
            "下一页",
        )
        self.page_count = QSpinBox()
        self.page_count.setAccessibleName("跳转页码")
        self.page_count.setToolTip("输入页码，按回车跳转")
        self.page_count.setButtonSymbols(QSpinBox.NoButtons)
        self.page_count.setMinimum(1)
        self.page_count.setFixedSize(86, 28)
        self.page_count.setKeyboardTracking(False)
        self.page_count.setAlignment(Qt.AlignCenter)
        self.page_count.valueChanged.connect(lambda value: self.page_to(value - 1))
        for w in (self.prev_page, self.page_count, self.next_page):
            pager.addWidget(w)
        self.book = QScrollArea()
        self.book.setFrameShape(QFrame.NoFrame)
        self.book.setWidgetResizable(True)
        self.book.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.book.setMinimumHeight(126)
        self.shelf = QWidget()
        self.shelf.setObjectName("frame")
        self.shelf.setAttribute(Qt.WA_StyledBackground)
        self.book.setWidget(self.shelf)
        self.grid = QGridLayout(self.shelf)
        self.grid.setAlignment(Qt.AlignTop)
        self.grid.setContentsMargins(0, 0, 3, 0)
        self.grid.setSpacing(9)
        main.addWidget(self.book, 1)
        self.gallery = {}
        self.rotation_checks = {}
        self.rotation_movies = {}
        self.rotation_name = ""
        self.page_index = 0
        self.empty = label("没有符合条件的动作", "description")
        self.empty.setAlignment(Qt.AlignCenter)
        main.addWidget(self.empty, 1)
        rule(main)
        line = strip(main)
        self.current = label("", "subtitle")
        self.current.setMaximumWidth(122)
        line.addWidget(self.current)
        self.quality = label("", "tiny")
        line.addWidget(self.quality)
        line.addStretch()
        self.star = button("", self.mark, "star", "mini", "收藏动作")
        self.star.setFixedSize(32, 32)
        line.addWidget(self.star)
        self.play = button(" 试播", self.again, "play", "light")
        line.addWidget(self.play)
        self.wear = button(
            "", self.assign_menu, "pin", "mini", "设为待机、近况或拖动动作"
        )
        self.wear.setFixedSize(31, 32)
        line.addWidget(self.wear)
        self.pick = button(
            " 带到小窝", self.use_item, "arrow-right", "primary", "", "#fff"
        )
        line.addWidget(self.pick)
        self.filter_items()

    def categories(self):
        menu = QMenu(self)

        def category(parent, name):
            item = parent.addAction(name)
            item.setCheckable(True)
            item.setChecked(self.folder == name and not self.term.text())
            item.triggered.connect(lambda _=False, k=name: self.set_category(k))

        for name in ("精选", "全部原片", "收藏", "最近使用"):
            category(menu, name)
        menu.addSeparator()
        for name in ("小福猩", "小粉猩", "双人时刻", "拖动"):
            category(menu, name)
        for title, group in (("按主题", THEMES), ("按近况 · " + ROLE[self.who], POOL)):
            section = menu.addMenu(title)
            for name in group:
                category(section, name)
        menu.addSeparator()
        for name in ("本机导入", "我的文件夹"):
            category(menu, name)
        menu.exec(self.group.mapToGlobal(self.group.rect().bottomLeft()))
        menu.deleteLater()

    def set_category(self, group):
        self.folder = group
        with QSignalBlocker(self.term):
            self.term.clear()
        self.filter_items()

    def filter_items(self):
        keys = list(MEDIA) + list(self.local_files) + list(self.external)
        defaults = self.default_pools()
        groups = {
            "精选": list(
                dict.fromkeys(
                    COMMON
                    + [
                        "wave",
                        "hello",
                        "a3518",
                        "a1221",
                        "a1487",
                        "v1054",
                        "v10154",
                        "v4194",
                        "v1590",
                        "v5011",
                    ]
                )
            ),
            "双人时刻": list(DUOS),
            "拖动": [
                "lift",
                "pink-drag",
                "a4917",
                "a4918",
                "a15",
                "a1500",
                "a3262",
                "drag",
            ],
            "小粉猩": list(PINK_SET),
            "小福猩": ORANGE,
            "本机导入": list(self.local_files),
            "我的文件夹": list(self.external),
            "最近使用": [k for k in self.v.get("recent", []) if self.available(k)],
            "全部原片": list(CLIPS),
            "收藏": [k for k in keys if k in self.favorites],
            **THEMES,
            **defaults,
        }
        query = self.term.text().strip().casefold()
        category = query or self.folder
        self.rotation_name = category if category in defaults else ""
        group_title = self.rotation_name or ("全库搜索" if query else self.folder)
        self.group.setText(group_title)
        self.group.setAccessibleName(group_title)
        if category in defaults:
            # An exact status search is a preview of this actor's default rotation.
            self.keys = list(defaults[category])
        elif query:
            by_tag = {
                k
                for label, items in groups.items()
                if query in label.casefold()
                for k in items
            }
            self.keys = [
                k
                for k in keys
                if k in by_tag
                or query in self.title_for(k).casefold()
                or (k in MEDIA and query in MEDIA[k]["search"].casefold())
            ]
        else:
            self.keys = list(groups[self.folder])
        prefix = "全库搜索 · " if query else ""
        self.found.setText(f"{prefix}{len(self.keys)} 个动作")
        self.empty.setVisible(not self.keys)
        self.book.setVisible(bool(self.keys))
        self.empty.setText(
            f"{ROLE[self.who]}暂无「{category}」原片"
            if category in defaults
            else "没有符合条件的动作"
            if query
            else {
                "收藏": "还没有收藏",
                "最近使用": "还没有试播记录",
                "本机导入": "尚未导入本机动图",
                "我的文件夹": "正在整理文件夹"
                if self.scan_timer.isActive()
                else "暂无可用的 GIF 文件夹",
            }.get(self.folder, "暂时没有动作")
        )
        self.page_to(0)

    def page_to(self, number, focus=None):
        total = max(1, (len(self.keys) + PAGE_SIZE - 1) // PAGE_SIZE)
        self.page_index = max(0, min(total - 1, number))
        self.prev_page.setEnabled(self.page_index > 0)
        self.next_page.setEnabled(self.page_index + 1 < total)
        with QSignalBlocker(self.page_count):
            self.page_count.setMaximum(total)
            self.page_count.setSuffix(f" / {total}")
            self.page_count.setValue(self.page_index + 1)
        for w in (self.prev_page, self.next_page, self.page_count):
            w.setVisible(total > 1)
        for movie in self.rotation_movies.values():
            movie.stop()
        self.rotation_movies.clear()
        while self.grid.count():
            item = self.grid.takeAt(0).widget()
            item.hide()
            item.deleteLater()
        self.gallery.clear()
        self.rotation_checks.clear()
        offset = self.page_index * PAGE_SIZE
        batch = self.keys[offset : offset + PAGE_SIZE]
        columns = min(3, len(batch)) if self.rotation_name else 5
        columns = max(1, columns)
        for i in range(5):
            self.grid.setColumnStretch(i, int(i < columns))
        for i, key in enumerate(batch):
            path = self.media_path(key)
            size = (136 if columns < 3 else 84) if self.rotation_name else 57
            item = tile(key, i, self.browse, size, title=self.title_for(key), path=path)
            item.setFixedWidth(min(204, 500 // columns) if self.rotation_name else 96)
            self.gallery[key] = item
            row, col = divmod(i, columns)
            if self.rotation_name:
                row *= 2
                movie = QMovie(str(original(key)), parent=item)
                movie.setScaledSize(item.iconSize())
                movie.frameChanged.connect(
                    lambda _, m=movie, b=item: b.setIcon(QIcon(m.currentPixmap()))
                )
                self.rotation_movies[key] = movie
                check = QCheckBox("参与轮换")
                check.setObjectName("inRotation")
                check.setAccessibleName(self.title_for(key) + "参与轮换")
                check.setCursor(Qt.PointingHandCursor)
                check.toggled.connect(lambda on, k=key: self.toggle_rotation(k, on))
                self.rotation_checks[key] = check
                self.grid.addWidget(check, row + 1, col, Qt.AlignHCenter)
                check.show()
            self.grid.addWidget(item, row, col, Qt.AlignHCenter)
            item.show()
        self.update_rotation_controls()
        self.sync_previews()
        enabled = [k for k, item in self.gallery.items() if item.isEnabled()]
        self.library_key = (
            focus if focus in enabled else (enabled[0] if enabled else "")
        )
        self.book.verticalScrollBar().setValue(0)
        self.library_selection()

    def edit_my_rotation(self):
        if self.local_status in POOL:
            self.open_page(1)
            self.set_category(self.local_status)

    def sync_previews(self, *, hidden=False):
        for key, movie in self.rotation_movies.items():
            if self.quiet:
                movie.stop()
                self.gallery[key].setIcon(QIcon(poster(key)))
            elif not hidden and self.book.isVisible() and not self.isMinimized():
                if movie.state() != QMovie.Running:
                    movie.start()
            else:
                movie.stop()

    def update_rotation_controls(self):
        name = self.rotation_name
        self.restore_rotation.hide()
        if not name:
            return
        active = self.rotation_pool(name)
        for key, check in self.rotation_checks.items():
            with QSignalBlocker(check):
                check.setChecked(key in active)
        custom = self.overrides().get(name)
        total = len(self.default_pools()[name])
        self.restore_rotation.setVisible(bool(custom) or len(active) != total)
        self.restore_rotation.setToolTip(
            f"恢复{ROLE[self.who]}「{name}」默认动作"
            + ("，取消自定义" if custom else "")
        )
        self.restore_rotation.setAccessibleName(self.restore_rotation.toolTip())
        note = f"轮换 {len(active)}/{total}" if total else name
        if custom:
            title = self.found.fontMetrics().elidedText(
                self.title_for(custom), Qt.ElideRight, 115
            )
            note = f"自定义 · {title}"
        if not total:
            self.empty.setText(
                f"「{name}」正在使用自定义动作"
                if custom
                else f"{ROLE[self.who]}暂无「{name}」原片"
            )
        self.found.setText(f"{ROLE[self.who]} · {note}")

    def toggle_rotation(self, key, enabled):
        name = self.rotation_name
        if not name or key not in self.default_pools()[name]:
            return
        skipped = self.skipped.setdefault(ROLE[self.who], {})
        excluded = set(skipped.get(name, []))
        if enabled:
            excluded.discard(key)
        else:
            excluded.add(key)
        skipped[name] = sorted(excluded)
        self.save_rotation()
        if name in self.overrides():
            self.toast("已保存轮换选择，还原自定义动作后生效")
        elif not self.rotation_pool(name):
            self.toast(f"{ROLE[self.who]}的「{name}」已暂停轮换")

    def restore_status_defaults(self):
        name = self.rotation_name
        if not name:
            return
        self.skipped.get(ROLE[self.who], {}).pop(name, None)
        if name in self.overrides():
            self.reset_override(name)
        self.save_rotation()
        self.toast(f"已恢复{ROLE[self.who]}的「{name}」默认动作")

    def save_rotation(self):
        self.store("skipped_status_clips", self.skipped)
        if self.desktop.status == self.rotation_name:
            self.desktop.rest()
        self.update_rotation_controls()
        self.refresh()

    def library_selection(self):
        key = self.library_key
        for k, b in self.gallery.items():
            b.setChecked(k == key)
        for w in (
            self.current,
            self.quality,
            self.star,
            self.play,
            self.pick,
            self.wear,
        ):
            w.setVisible(bool(key))
        self.shuffle.setEnabled(bool(self.keys))
        if not key:
            return
        self.pick.setEnabled(key in CLIPS)
        self.pick.setToolTip(
            "仅动作册的 520 个动作可发送" if key not in CLIPS else "放到小窝，尚未发送"
        )
        title = self.title_for(key)
        self.current.setText(
            self.current.fontMetrics().elidedText(title, Qt.ElideRight, 118)
        )
        self.current.setToolTip(title)
        self.quality.setText(MEDIA[key]["cast"] if key in MEDIA else "仅本机")
        self.star.setIcon(icon("star", ROSE if key in self.favorites else MUTED))
        self.star.setObjectName("selected" if key in self.favorites else "mini")
        self.star.style().unpolish(self.star)
        self.star.style().polish(self.star)
        self.star.setToolTip("取消收藏" if key in self.favorites else "收藏动作")
        self.star.setAccessibleName(self.star.toolTip())

    def mark(self):
        key = self.library_key
        if key in self.favorites:
            self.favorites.remove(key)
            self.toast("已移出收藏")
        else:
            self.favorites.add(key)
            self.toast("已加入收藏")
        self.store("stars", sorted(self.favorites))
        if self.folder == "收藏" and not self.term.text():
            index = self.page_index
            previous = self.book.verticalScrollBar().value()
            self.keys.remove(key)
            if not self.keys:
                self.filter_items()
            else:
                self.found.setText(f"{len(self.keys)} 个动作")
                self.page_to(index)
                self.book.verticalScrollBar().setValue(previous)
        else:
            self.library_selection()

    def browse(self, key):
        if key not in self.gallery:
            if key not in self.keys:
                return
            self.page_to(self.keys.index(key) // PAGE_SIZE, key)
        if not self.gallery[key].isEnabled():
            self.toast("这个文件暂时无法播放")
            return
        self.library_key = key
        self.library_selection()
        self.book.ensureWidgetVisible(self.gallery[key], 0, 6)
        self.again()

    def again(self):
        if not self.library_key:
            return
        self.remember_clip(self.library_key)
        self.show_pet()
        self.desktop.play(self.library_key)

    def remember_clip(self, key):
        recent = self.v.get("recent", [])
        if not recent or recent[0] != key:
            self.store("recent", [key] + [k for k in recent if k != key][:39])

    def random_key(self):
        keys = [key for key in self.keys if key != self.library_key]
        if self.keys:
            self.browse(random.choice(keys or self.keys))

    def use_item(self):
        if self.library_key not in CLIPS:
            return
        self.step(0)
        self.choose(self.library_key)

    def assign_menu(self):
        names = [("设为" + ROLE[self.who] + "待机", ""), ("拖动时播放", "拖动")]
        names.extend((f"{s}时播放", s) for s in POOL)
        action_menu(self.wear, names, self.assign)

    def assign(self, status):
        if not status:
            self.wear_key()
            return
        overrides = self.v.get("assign:" + str(self.who), {})
        overrides[status] = self.library_key
        self.store("assign:" + str(self.who), overrides)
        self.desktop.context = None
        self.desktop.rest()
        self.update_rotation_controls()
        self.refresh()
        self.toast(
            f"{ROLE[self.who]} · {status} 已设为「{self.title_for(self.library_key)[:10]}」"
        )

    def wear_key(self):
        self.store("pinned:" + str(self.who), self.library_key)
        self.desktop.rest()
        self.show_pet()
        self.refresh()
        self.toast("已设好，结束近况后开始待机" if self.display() else "已设为本机待机")

    def folders_menu(self):
        menu = QMenu(self)
        menu.addAction(icon("plus"), "添加文件夹", self.import_folder)
        if self.roots:
            menu.addAction(
                icon("refresh-cw"), "重新扫描", lambda: self.start_scan(True)
            )
            submenu = menu.addMenu("断开文件夹（保留原文件）")
            for path in self.roots:
                act = submenu.addAction(
                    submenu.fontMetrics()
                    .elidedText(path, Qt.ElideMiddle, 400)
                    .replace("&", "&&")
                )
                act.triggered.connect(
                    lambda _=False, p=path: self.change_folders(
                        [r for r in self.roots if r != p]
                    )
                )
        menu.exec(self.folders_btn.mapToGlobal(self.folders_btn.rect().bottomLeft()))
        menu.deleteLater()

    def import_folder(self):
        root = QFileDialog.getExistingDirectory(self, "添加一个本机表情文件夹")
        if root:
            self.change_folders(self.roots + [root])

    def import_gifs(self):
        selected, _ = QFileDialog.getOpenFileNames(
            self, "选择本机动图", "", "GIF 动图 (*.gif)"
        )
        self.copy_gifs(selected)
