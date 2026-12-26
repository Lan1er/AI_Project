from dataclasses import replace
from datetime import date

from PySide6.QtCore import QByteArray, Qt, QThreadPool
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QInputDialog,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QScrollArea,
)

from .. import __version__
from ..storage.config import load, save
from ..storage.library import Library
from . import pages
from .art import icon, logo
from .chat import Chat
from .imports import ImportBar
from .knowledge import Knowledge
from .practice import Practice
from .storage import storage
from .study import Study
from .style import style
from .widgets import box, button, label, row, rule
from .workers import Check

MENU = [
    ("首页", "home"),
    ("知识库", "book"),
    ("AI 问答", "chat"),
    ("智能练习", "pen"),
    ("模拟考试", "exam"),
    ("错题本", "mark"),
    ("学习统计", "stats"),
    ("存储管理", "drive"),
    ("设置", "settings"),
]


class Window(QMainWindow):
    def __init__(self, path):
        super().__init__()
        self.path = path
        self.cfg = load(path)
        self.library = Library(self.cfg.directory)
        self.health = None, "检测中"
        self.busy = False
        self.index = 0
        self.course_id = self.topic_id = None
        self.chat_mode = "strict"
        self.chat_running = False
        self.setWindowTitle("ForExam · 学习工作台")
        self.setWindowIcon(QIcon(logo()))
        self.setMinimumSize(966, 695)
        self.resize(1160, 770)
        if self.cfg.geometry:
            self.restoreGeometry(QByteArray.fromBase64(self.cfg.geometry.encode()))
        root, h = box(horizontal=True, gap=0)
        self.setCentralWidget(root)
        side, v = box("side", pad=16, gap=5)
        side.setFixedWidth(206)
        h.addWidget(side)
        pic = label("")
        pic.setPixmap(logo())
        v.addSpacing(7)
        v.addWidget(row(pic, label("ForExam", "brand"), None))
        v.addSpacing(23)
        self.nav = []
        for i, (name, symbol) in enumerate(MENU):
            if i in (0, 3):
                if i:
                    v.addSpacing(13)
                v.addWidget(label("   学习空间" if not i else "   复习与考试", "small"))
            if i == 7:
                v.addStretch()
                v.addWidget(rule())
                v.addSpacing(6)
            b = button(
                "   " + name,
                lambda checked=False, n=i: self.select_page(n),
                "nav",
                symbol,
            )
            b.setCheckable(True)
            self.nav.append(b)
            v.addWidget(b)
        v.addWidget(label("    ForExam     v" + __version__, "muted"))
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        right, content = box(gap=0)
        content.addWidget(self.scroll, 1)
        self.imports = ImportBar()
        self.imports.complete.connect(self.imported)
        content.addWidget(self.imports)
        h.addWidget(right, 1)
        self.setStyleSheet(style(self.cfg.dark))
        self.navigate(0)
        self.refresh()

    def apply(self, new):
        new.validate()
        if new.directory != self.cfg.directory and self.imports.task:
            raise ValueError("正在导入，请等待完成后再切换资料库")
        library = (
            Library(new.directory)
            if new.directory != self.cfg.directory
            else self.library
        )
        save(self.path, new)
        if new.directory != self.cfg.directory:
            self.course_id = self.topic_id = None
            self.imports.hide()
        self.cfg, self.library = new, library

    def imported(self):
        self.refresh()
        if self.index == 1:
            view = self.scroll.widget().findChild(Knowledge)
            if view and hasattr(view, "table"):
                view.reload()
        elif self.index == 3:
            practice = self.scroll.widget().findChild(Practice)
            if hasattr(practice, "file"):
                practice.documents()
        elif self.index in (0, 7):
            self.navigate(self.index)

    def open_course(self, course):
        self.course_id = course
        self.topic_id = None
        self.navigate(1)

    def create(self):
        dlg = QInputDialog(self)
        dlg.setWindowTitle("新建课程")
        dlg.setLabelText("课程名称")
        dlg.setTextValue("")
        dlg.setOkButtonText("创建")
        dlg.setCancelButtonText("取消")
        dlg.resize(355, 150)
        dlg.findChild(QLineEdit).setMaxLength(60)
        while dlg.exec():
            try:
                cid = self.library.create(dlg.textValue())
            except ValueError as error:
                dlg.setLabelText(str(error))
                continue
            self.open_course(cid)
            break
        dlg.deleteLater()

    def refresh(self):
        if self.busy:
            return
        self.busy = True
        self.check = Check()
        self.check.signals.done.connect(self.checked)
        QThreadPool.globalInstance().start(self.check)

    def checked(self, online, model):
        self.health = online, model
        self.busy = False
        if self.index == 0:
            self.navigate(0)

    def theme(self):
        self.apply(replace(self.cfg, dark=not self.cfg.dark))
        self.setStyleSheet(style(self.cfg.dark))
        self.theme_button.setIcon(icon("sun" if self.cfg.dark else "moon", "#8991a7"))
        self.update_nav()
        widget = self.scroll.widget()
        if self.index == 2:
            widget.findChild(Chat).recolor()
        elif self.index == 3:
            practice = widget.findChild(Practice)
            if hasattr(practice, "solver"):
                practice.solver.recolor()
        elif self.index == 5:
            study = widget.findChild(Study)
            if hasattr(study, "section"):
                study.section.preview(study.section.list.currentRow())

    def open_bank(self):
        self.navigate(3)
        practice = self.scroll.widget().findChild(Practice)
        if hasattr(practice, "tabs"):
            practice.tabs.setCurrentIndex(1)

    def select_page(self, index):
        if index == self.index:
            self.nav[index].setChecked(True)
        else:
            self.navigate(index)

    def update_nav(self):
        for i, b in enumerate(self.nav):
            b.setChecked(i == self.index)
            b.setIcon(
                icon(
                    MENU[i][1],
                    ("#afa8ff" if self.cfg.dark else "#6256de")
                    if i == self.index
                    else "#8991a7",
                )
            )

    def navigate(self, index):
        self.index = index
        self.update_nav()
        page, v = box("body", pad=26, gap=16)
        title = label("学习工作台" if index == 0 else MENU[index][0], "title")
        switch = button("", self.theme, "outline", "sun" if self.cfg.dark else "moon")
        self.theme_button = switch
        switch.setToolTip("切换明暗主题")
        now = date.today()
        v.addWidget(
            row(
                title,
                None,
                label(
                    f"{now.year}年{now.month}月{now.day}日    星期{'一二三四五六日'[now.weekday()]}  ",
                    "muted",
                ),
                switch,
            )
        )
        if index == 0:
            pages.home(self, v)
        elif index == 1:
            v.addWidget(Knowledge(self), 1)
        elif index == 2:
            v.addWidget(Chat(self), 1)
        elif index == 3:
            v.addWidget(Practice(self), 1)
        elif index in (4, 5, 6):
            v.addWidget(Study(self, index), 1)
        elif index == 7:
            storage(self, v)
        elif index == 8:
            pages.settings(self, v)
        if index in (7, 8):
            v.addStretch()
        # Navigation can originate inside a combo or button on the outgoing page.
        old = self.scroll.takeWidget()
        if old is not None:
            old.hide()
            old.deleteLater()
        self.scroll.setWidget(page)

    def closeEvent(self, event):
        if self.chat_running:
            event.ignore()
            self.scroll.widget().findChild(Chat).cancel()
            return
        if self.imports.task:
            event.ignore()
            if (
                QMessageBox.question(
                    self,
                    "正在导入",
                    "取消剩余导入？已完成的资料会保留，停止后可关闭窗口。",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                == QMessageBox.Yes
            ):
                self.imports.stop()
            return
        try:
            save(
                self.path,
                replace(
                    self.cfg, geometry=bytes(self.saveGeometry().toBase64()).decode()
                ),
            )
        except OSError as e:
            QMessageBox.warning(self, "无法保存窗口设置", str(e))
        event.accept()
