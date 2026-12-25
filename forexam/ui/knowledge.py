from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCursor, QIcon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFileDialog,
    QFrame,
    QHeaderView,
    QInputDialog,
    QLineEdit,
    QMenu,
    QMessageBox,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from ..ingestion.readers import READERS
from ..retrieval.index import CourseIndex
from ..services.importer import ImportBatch
from .art import svg
from .index_tasks import run_task
from .preview import Preview
from .search import Search, update_index
from .widgets import box, button, label, limited_combo, row


class DropZone(QFrame):
    files = Signal(list)

    def __init__(self):
        super().__init__()
        self.setObjectName("drop")
        self.setAcceptDrops(True)

    @staticmethod
    def local(event):
        return [
            url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()
        ]

    def highlight(self, active):
        self.setProperty("active", active)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def dragEnterEvent(self, event):
        if self.local(event):
            self.highlight(True)
            event.setDropAction(Qt.CopyAction)
            event.accept()

    def dragLeaveEvent(self, event):
        self.highlight(False)

    def dropEvent(self, event):
        self.highlight(False)
        paths = self.local(event)
        if paths:
            event.setDropAction(Qt.CopyAction)
            event.accept()
            self.files.emit(paths)


def confirmed(parent, message):
    dialog = QMessageBox(QMessageBox.Warning, "确认删除", message, parent=parent)
    dialog.setTextFormat(Qt.PlainText)
    remove = dialog.addButton("删除", QMessageBox.DestructiveRole)
    cancel = dialog.addButton("取消", QMessageBox.RejectRole)
    dialog.setDefaultButton(cancel)
    dialog.exec()
    return dialog.clickedButton() == remove


def prompt(parent, title, value=""):
    dlg = QInputDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setLabelText(title)
    dlg.setTextValue(value)
    dlg.findChild(QLineEdit).setMaxLength(60)
    dlg.setOkButtonText("保存")
    dlg.setCancelButtonText("取消")
    dlg.resize(380, 145)
    ok = dlg.exec()
    text = dlg.textValue().strip()
    dlg.deleteLater()
    return text if ok else None


def size_text(size):
    if size < 1024:
        return f"{size} B"
    if size < 1024**2:
        return f"{size / 1024:.1f} KB"
    return f"{size / 1024**2:.1f} MB"


class Knowledge(QFrame):
    def __init__(self, window):
        super().__init__()
        self.host = window
        self.db = window.library
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(0, 0, 0, 0)
        self.v.setSpacing(16)
        self.catalogue = {i: (n, s) for i, n, s in self.db.catalogue()}
        if not self.catalogue:
            panel, layout = box("card", pad=40, gap=16)
            layout.addStretch()
            layout.addWidget(label("先创建一门课程", "head"), 0, Qt.AlignCenter)
            layout.addWidget(
                label("课程里可以新建主题，归类课件、讲义和复习笔记。", "muted"),
                0,
                Qt.AlignCenter,
            )
            layout.addWidget(
                button(" 新建课程", window.create, "primary", "plus", "white"),
                0,
                Qt.AlignCenter,
            )
            layout.addStretch()
            self.v.addWidget(panel)
            return
        if window.course_id not in self.catalogue:
            window.course_id = next(iter(self.catalogue))
            window.topic_id = None
        self.course = window.course_id
        self.topics = dict(self.db.topics(self.course))
        self.course_picker = limited_combo()
        for cid, (name, term) in self.catalogue.items():
            self.course_picker.addItem(f"{term}  /  {name}" if term else name, cid)
        self.course_picker.setCurrentIndex(self.course_picker.findData(self.course))
        self.course_picker.currentIndexChanged.connect(self.switch_course)
        self.options = button("管理课程", self.course_menu, "outline")
        self.v.addWidget(
            row(
                label("当前课程", "muted"),
                self.course_picker,
                self.options,
                button(" 新建课程", window.create, "outline", "plus"),
            )
        )
        self.topic_picker = limited_combo()
        self.topic_picker.addItem("全部主题", None)
        self.topic_picker.addItem("未分类", 0)
        for tid, name in self.topics.items():
            self.topic_picker.addItem(name, tid)
        self.topic_picker.setCurrentIndex(
            max(0, self.topic_picker.findData(window.topic_id))
        )
        self.host.topic_id = self.topic_picker.currentData()
        self.topic_picker.currentIndexChanged.connect(self.switch_topic)
        self.edit = button("编辑主题", self.topic_menu)
        self.v.addWidget(
            row(
                label("当前主题", "muted"),
                self.topic_picker,
                self.edit,
                button(" 新建主题", self.new_topic, "outline", "plus"),
            )
        )
        self.zone = DropZone()
        self.zone.files.connect(self.start)
        zone_layout = QVBoxLayout(self.zone)
        zone_layout.setContentsMargins(18, 18, 18, 18)
        text, lines = box(gap=7)
        self.target = label("", "head")
        self.target.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        lines.addWidget(self.target)
        lines.addWidget(
            label("PDF、PPT、Word、图片、TXT、Markdown   ·   支持多选", "muted")
        )
        pic = label("")
        pic.setPixmap(
            svg(
                '<path d="M2 11Q2 7 6 7H20L25 13H46Q50 13 50 17V39H2Z" fill="#9686ff"/><rect x="9" y="15" width="34" height="19" rx="3" fill="white"/><path d="M0 23H52L49 41Q49 44 45 44H7Q3 44 3 41Z" fill="#6755dc"/><path d="M26 39V28M21 33L26 28L31 33" stroke="white" stroke-width="2.5" fill="none"/>',
                52,
                48,
            )
        )
        strip = row(pic, text, button("选择文件", self.browse, "primary"))
        strip.layout().setStretch(1, 1)
        zone_layout.addWidget(strip)
        self.v.addWidget(self.zone)
        self.summary = label("", "muted")
        self.summary.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.auto = QCheckBox("导入后更新")
        self.auto.setChecked(self.host.cfg.auto_index)
        self.auto.setToolTip(
            "开启后，成功导入新资料时自动更新所在课程的 BGE-M3 和 BM25 索引"
        )
        self.auto.toggled.connect(
            lambda enabled: self.host.apply(replace(self.host.cfg, auto_index=enabled))
        )
        self.update_btn = button("更新索引", self.build, "outline", "refresh")
        self.update_btn.setToolTip("为整门课程建立索引，仅处理新增或变更的资料")
        self.lookup_btn = button("检索原文", self.lookup, "primary")
        strip = row(
            label("BGE-M3", "pill"),
            self.summary,
            self.auto,
            self.update_btn,
            self.lookup_btn,
        )
        strip.layout().setStretch(1, 1)
        self.v.addWidget(strip)
        panel, layout = box("card", pad=18, gap=12)
        self.count = label("", "pill")
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("按文件名筛选")
        self.search.setMaximumWidth(215)
        self.search.textChanged.connect(self.populate)
        layout.addWidget(row(label("课程资料", "head"), self.count, None, self.search))
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["文件名", "主题", "大小", "索引状态", "操作"]
        )
        self.table.verticalHeader().hide()
        self.table.setShowGrid(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.verticalHeader().setDefaultSectionSize(53)
        self.table.setMinimumHeight(175)
        header = self.table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        header.setSectionResizeMode(QHeaderView.Fixed)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for i, width in enumerate([112, 85, 106, 112], 1):
            self.table.setColumnWidth(i, width)
        self.table.cellDoubleClicked.connect(
            lambda i, _: self.preview(self.visible_docs[i])
        )
        layout.addWidget(self.table, 1)
        self.empty = label("", "muted")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setMinimumHeight(155)
        layout.addWidget(self.empty, 1)
        self.v.addWidget(panel, 1)
        self.reload()
        self.switch_topic()

    def reload(self):
        self.docs = self.db.documents(self.course)
        state = CourseIndex(self.db, self.course).summary()
        self.state = state
        n = len(state.counts) if state.ready else 0
        text = (
            f"已索引 {n}/{len(self.docs)} 份 · {sum(state.counts.values())} 个片段"
            if state.ready
            else ("仅关键词索引" if state.counts else "等待建立索引")
        )
        self.summary.setText(text)
        self.summary.setToolTip("整门课程 · " + text)
        self.set_busy(bool(self.host.imports.task))
        self.populate()

    def build(self):
        n = update_index(self.host, self.db, self.course)
        self.host.refresh()
        self.reload()
        if n == 0:
            self.summary.setText("已是最新 · 无需更新")

    def lookup(self):
        scope = (
            self.course_picker.currentText()
            + "   /   "
            + self.topic_picker.currentText()
        )
        dlg = Search(
            self,
            self.db,
            self.course,
            self.topic_picker.currentData(),
            scope,
            self.state.ready,
        )
        dlg.exec()
        dlg.deleteLater()
        self.host.refresh()

    def set_busy(self, busy):
        for control in (self.zone, self.options, self.edit, self.auto):
            control.setEnabled(not busy)
        self.update_btn.setEnabled(not busy and bool(self.docs))
        self.lookup_btn.setEnabled(not busy and bool(self.state.counts))

    def switch_course(self):
        self.host.open_course(self.course_picker.currentData())

    def switch_topic(self):
        topic = self.topic_picker.currentData()
        self.host.topic_id = topic
        self.edit.setVisible(bool(topic))
        self.zone.setToolTip(self.topics.get(topic, "未分类"))
        hint = "拖入文件，保存到" + ("当前主题" if topic else "「未分类」")
        self.target.setText(hint)
        self.populate()

    def course_menu(self):
        menu = QMenu(self)
        rename = menu.addAction("修改课程名")
        semester = menu.addAction("设置学期")
        remove = menu.addAction("删除课程")
        choice = menu.exec(QCursor.pos())
        name, term = self.catalogue[self.course]
        if choice == remove:
            if not confirmed(
                self,
                f"删除「{name}」和其中的 {len(self.docs)} 份资料、全部主题、对话、题库及作答记录？此操作无法撤销，外部文件保留。",
            ):
                return
            self.db.remove_course(self.course)
        elif choice == rename or choice == semester:
            value = prompt(
                self,
                "修改课程名" if choice == rename else "学期（留空可取消）",
                name if choice == rename else term,
            )
            if value is None:
                return
            self.db.edit_course(
                self.course,
                value if choice == rename else name,
                value if choice == semester else term,
            )
        else:
            return
        self.host.navigate(1)

    def new_topic(self):
        name = prompt(self, "新建主题")
        if name is not None:
            self.host.topic_id = self.db.edit_topic(self.course, name)
            self.host.navigate(1)

    def topic_menu(self):
        tid = self.topic_picker.currentData()
        menu = QMenu(self)
        edit = menu.addAction("修改主题名")
        delete = menu.addAction("删除主题")
        action = menu.exec(QCursor.pos())
        if action == edit:
            name = prompt(self, "修改主题名", self.topics[tid])
            if name is None:
                return
            self.db.edit_topic(self.course, name, tid)
        elif action == delete and confirmed(
            self, "删除该主题？其中的文件将移到「未分类」。"
        ):
            self.db.remove_topic(self.course, tid)
            self.host.topic_id = 0
        else:
            return
        self.host.navigate(1)

    def browse(self):
        types = " ".join("*" + ext for ext in READERS)
        names, _ = QFileDialog.getOpenFileNames(
            self, "导入资料", "", f"课程资料 ({types})"
        )
        if names:
            self.start(names)

    def start(self, paths):
        if self.host.imports.task or not paths:
            return
        self.host.imports.start(
            ImportBatch(
                self.db, self.course, self.topic_picker.currentData() or None, paths
            ),
            self.auto.isChecked(),
        )
        self.set_busy(True)

    def populate(self):
        query = self.search.text().casefold()
        topic = self.topic_picker.currentData()
        self.visible_docs = [
            d
            for d in self.docs
            if (topic is None or (d.topic_id or 0) == topic)
            and query in d.name.casefold()
        ]
        self.count.setText(str(len(self.visible_docs)))
        self.empty.setText(
            "没有匹配的资料" if query else "暂无资料，选择文件或拖入上方区域开始导入"
        )
        self.empty.setVisible(not self.visible_docs)
        self.table.setVisible(bool(self.visible_docs))
        self.table.setRowCount(0)
        self.table.setRowCount(len(self.visible_docs))
        for i, doc in enumerate(self.visible_docs):
            for j, text in enumerate(
                [
                    doc.name,
                    self.topics.get(doc.topic_id, "未分类"),
                    size_text(doc.size),
                    f"{doc.chars:,} 字",
                ]
            ):
                item = QTableWidgetItem(text)
                if j == 0:
                    ext = Path(doc.name).suffix.lower()
                    tone = {
                        ".pdf": "#e06764",
                        ".pptx": "#e28b46",
                        ".ppt": "#e28b46",
                        ".doc": "#558ce0",
                        ".docx": "#558ce0",
                        ".md": "#7866d7",
                    }.get(ext, "#38a79e")
                    item.setIcon(
                        QIcon(
                            svg(
                                f'<path d="M3 1H12L19 8V21H3Z" fill="{tone}"/><path d="M12 1V8H19" fill="#ffffff" opacity=".6"/><path d="M6 12H16M6 16H13" stroke="white" stroke-width="1.6"/>',
                                22,
                                22,
                            )
                        )
                    )
                item.setToolTip(text + ("\n导入日期  " + doc.added if not j else ""))
                if j == 3:
                    n = self.state.counts.get(doc.id, 0)
                    status = (
                        f"{n} 个片段"
                        if n and self.state.ready
                        else ("仅关键词" if n else "待索引")
                    )
                    item.setToolTip(f"{doc.chars:,} 字 · {status}")
                    item.setText(status)
                self.table.setItem(i, j, item)
            actions = row(
                button("预览", lambda _, d=doc: self.preview(d), "smallAction"),
                button("•••", lambda _, d=doc: self.more(d), "smallAction"),
            )
            actions.layout().setSpacing(1)
            self.table.setCellWidget(i, 4, actions)

    def preview(self, doc):
        dlg = Preview(self, doc, self.db.sections(doc.id))
        dlg.exec()
        dlg.deleteLater()

    def more(self, doc):
        if self.host.imports.task:
            QMessageBox.information(self, "正在导入", "请等待导入结束后再整理资料。")
            return
        menu = QMenu(self)
        move = menu.addMenu("移动到主题")
        actions = {
            move.addAction(name.replace("&", "&&")): tid
            for tid, name in [(None, "未分类"), *self.topics.items()]
            if tid != doc.topic_id
        }
        move.setEnabled(bool(actions))
        delete = menu.addAction("删除资料")
        action = menu.exec(QCursor.pos())
        if action in actions:
            self.db.move(self.course, doc.id, actions[action])
        elif action == delete and confirmed(
            self, f"删除「{doc.name}」的库内副本和解析文字？原始文件不受影响。"
        ):
            run_task(
                self,
                "移除资料与索引",
                lambda *_: self.db.remove_document(self.course, doc.id),
                False,
            )
        else:
            return
        self.reload()
