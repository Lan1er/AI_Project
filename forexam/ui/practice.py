"""Practice workspace. Use the existing course library and cloud settings."""

import json
from itertools import groupby
from pathlib import Path

from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
)

from ..graphs.practice import BATCH, generate
from ..ingestion.readers import READERS, read
from ..retrieval.index import CourseIndex
from ..services.paper import TYPES, parse_paper, plan
from .index_tasks import run_task
from .knowledge import confirmed
from .paper import Paper
from .preview import Preview
from .quiz import Quiz, rich, solution, statement
from .solver import Solver
from .widgets import box, button, label, limited_combo, row, rule


def choices(values):
    w = limited_combo()
    w.addItems(values)
    return w


class Practice(QFrame):
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.db = host.library
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(14)
        self.course = limited_combo()
        self.topic = limited_combo()
        for cid, name, term in self.db.catalogue():
            self.course.addItem(f"{term} / {name}" if term else name, cid)
        if not self.course.count():
            card, layout = box("card", pad=30)
            layout.addWidget(label("先创建课程，用来保存试题和作答记录。", "head"))
            layout.addWidget(button("新建课程", host.create, "primary"))
            v.addWidget(card)
            return
        self.course.setCurrentIndex(max(0, self.course.findData(host.course_id)))
        v.addWidget(row(self.course, self.topic))
        self.tabs = QTabWidget()
        v.addWidget(self.tabs, 1)
        self.setup(self.tab("AI 出题"))
        self.bank(self.tab("我的题库"))
        self.solver = Solver(self, self.tab("AI 解题"))
        self.history = QListWidget()
        h = self.tab("练习记录")
        h.addWidget(label("本课程所有作答，双击查看答案和评分详情。", "muted"))
        h.addWidget(self.history)
        self.history.itemDoubleClicked.connect(self.review)
        self.course.currentIndexChanged.connect(self.refresh)
        self.topic.currentIndexChanged.connect(self.documents)
        initial_topic = host.topic_id
        self.refresh()
        self.topic.setCurrentIndex(max(0, self.topic.findData(initial_topic)))

    def tab(self, name):
        card, v = box("card", pad=16, gap=9)
        self.tabs.addTab(card, name)
        return v

    def setup(self, v):
        self.file = limited_combo()
        self.title = QLineEdit()
        self.title.setPlaceholderText("练习名称（可选）")
        self.title.setMaxLength(60)
        v.addWidget(
            row(self.title, self.file, button("导入试卷", self.load_paper, "outline"))
        )
        self.difficulty = choices(["难度混合", "简单", "中等", "困难"])
        self.language = choices(["中文", "英文", "跟随资料"])
        self.policy = choices(["严格依据资料", "允许知识拓展"])
        v.addWidget(row(self.difficulty, self.language, self.policy))
        v.addWidget(rule())
        self.pattern = QPlainTextEdit("单选题 3\n多选题 1\n判断题 1")
        self.pattern.setMinimumHeight(103)
        self.pattern.setMaximumHeight(140)
        self.pattern.setPlaceholderText("每行一种题型和数量")
        self.count = label("", "pill")
        self.pattern.textChanged.connect(self.update_count)
        self.generate_button = button("生成练习", self.create, "primary")
        add = QPushButton("＋ 添加题型")
        add.setObjectName("outline")
        menu = QMenu(add)
        for kind in TYPES:
            menu.addAction(kind, lambda checked=False, k=kind: self.add_kind(k))
        add.setMenu(menu)
        self.update_count()
        v.addWidget(
            row(
                label("题型与数量", "head"),
                self.count,
                None,
                label("每行填写题型和数量", "muted"),
                add,
            )
        )
        v.addWidget(self.pattern, 1)
        self.focus = QLineEdit()
        self.focus.setPlaceholderText("重点检索词（可选） · 留空时分散选取资料")
        self.focus.setMaxLength(300)
        self.extra = QLineEdit()
        self.extra.setPlaceholderText("额外要求，例如以情境题为主，计算题列出评分点")
        self.extra.setMaxLength(500)
        v.addWidget(self.focus)
        v.addWidget(self.extra)
        note = label(
            "导入可直接练原题或仅套用题型。生成新题需要已建索引的课程资料。", "muted"
        )
        note.setWordWrap(True)
        footer = row(note, self.generate_button)
        footer.layout().setStretch(0, 1)
        v.addWidget(footer)

    def add_kind(self, kind):
        lines = self.pattern.toPlainText().rstrip().splitlines()
        for i, line in enumerate(lines):
            parts = line.split()
            if (
                len(parts) == 2
                and parts[0] == kind
                and parts[1].isdecimal()
                and len(parts[1]) <= 3
            ):
                lines[i] = f"{kind} {int(parts[1]) + 1}"
                break
        else:
            lines.append(f"{kind} 1")
        self.pattern.selectAll()
        self.pattern.insertPlainText("\n".join(lines))

    def update_count(self):
        try:
            kinds = plan(self.pattern.toPlainText())
            self.count.setText(f"共 {len(kinds)} 题")
            self.generate_button.setEnabled(True)
            self.count.setToolTip("")
        except ValueError as error:
            self.generate_button.setEnabled(False)
            self.count.setText(
                "请填写 1 至 100 题" if "100" in str(error) else "示例  单选题 5"
            )
            self.count.setToolTip(str(error))

    def bank(self, v):
        self.empty_bank = button(
            "还没有试题，去导入试卷或生成练习  ›",
            lambda: self.tabs.setCurrentIndex(0),
            "outline",
        )
        v.addWidget(self.empty_bank)
        self.bank_content, v_inner = box(gap=9)
        v.addWidget(self.bank_content, 1)
        v = v_inner
        self.sets = limited_combo()
        self.sets.currentIndexChanged.connect(self.show_set)
        v.addWidget(
            row(
                self.sets,
                button("套用题型", self.reuse, "outline"),
                button("整组练习", lambda: self.start(True), "primary"),
            )
        )
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda: self.start(False))
        v.addWidget(self.list, 1)
        v.addWidget(
            row(
                button("练选中题", lambda: self.start(False), "outline"),
                button("查看解析", self.preview),
                button("同型再出", self.similar),
                None,
                button("删除单题", lambda: self.delete("one")),
                button("删除本组", lambda: self.delete("set")),
                button("清空题库", self.clear_bank, "danger"),
            )
        )
        v.addWidget(
            label("按课程保存，主题筛选仅用于出题与解题。清空索引不影响题库。", "muted")
        )

    def refresh(self):
        self.cid = self.course.currentData()
        self.topic.blockSignals(True)
        self.topic.clear()
        self.topic.addItem("全部主题", None)
        self.topic.addItem("未分类", 0)
        for tid, name in self.db.topics(self.cid):
            self.topic.addItem(name, tid)
        self.topic.blockSignals(False)
        self.documents()
        self.reload()
        self.solver.result = ""
        self.solver.view.clear()
        self.solver.input.clear()

    def documents(self):
        self.host.course_id = self.cid
        self.host.topic_id = self.topic.currentData()
        selected = self.file.currentData()
        self.file.clear()
        self.file.addItem("范围内全部资料", None)
        topic = self.topic.currentData()
        for d in self.db.documents(self.cid):
            if topic is None or (d.topic_id or 0) == topic:
                self.file.addItem(d.name, d.id)
        self.file.setCurrentIndex(max(0, self.file.findData(selected)))

    def reload(self, sid=None):
        self.sets.blockSignals(True)
        self.sets.clear()
        for key, title, created, size in self.db.sets(self.cid):
            self.sets.addItem(f"{title}  ·  {size} 题  ·  {created}", key)
        if self.sets.count():
            self.sets.setCurrentIndex(max(0, self.sets.findData(sid)))
        else:
            self.sets.addItem("暂无练习，请先导入或生成试题", None)
        self.sets.blockSignals(False)
        self.show_set()
        self.history.clear()
        self.logs = self.db.attempts(self.cid)
        for _, created, title, score, _, _, raw in self.logs:
            self.history.addItem(
                f"{created}    {score}/10    {title}  ·  {json.loads(raw)['stem'][:45]}"
            )

    def show_set(self):
        self.list.clear()
        self.items = self.db.items(self.cid, self.sets.currentData())
        self.empty_bank.setVisible(not self.items)
        self.bank_content.setEnabled(bool(self.items))
        for n, (_, q) in enumerate(self.items, 1):
            self.list.addItem(
                f"  {n:02}    {q['kind']}    {' '.join(q['stem'].split())[:95]}"
            )

    def selected(self):
        i = self.list.currentRow()
        if i < 0:
            QMessageBox.information(self, "题库", "请先选中一道题。")
            return None
        return self.items[i]

    def start(self, whole):
        if not self.items:
            return
        item = None if whole else self.selected()
        if not whole and not item:
            return
        dlg = Quiz(self, self.items if whole else [item])
        dlg.exec()
        dlg.deleteLater()
        self.reload(self.sets.currentData())

    def details(self, q, extra=""):
        dlg = QDialog(self)
        dlg.setWindowTitle("题目与解析")
        dlg.resize(730, 560)
        view = QTextBrowser()
        view.setOpenLinks(False)
        view.setHtml(
            rich(statement(q) + "\n\n---\n\n" + extra + solution(q), self.host.cfg.dark)
        )
        layout = QVBoxLayout(dlg)
        layout.addWidget(view)
        if q.get("doc"):
            layout.addWidget(
                button("查看课程原文", lambda: self.source(dlg, q), "outline")
            )
        dlg.exec()
        dlg.deleteLater()

    def preview(self):
        item = self.selected()
        if item:
            self.details(item[1])

    def source(self, parent, q):
        doc = next((d for d in self.db.documents(self.cid) if d.id == q["doc"]), None)
        if (
            not doc
            or not q.get("digest")
            or CourseIndex(self.db, self.cid).sources().get(doc.id) != q["digest"]
        ):
            QMessageBox.information(
                self, "来源", "原资料已移除或发生变化，仍可查看题目中的来源摘录。"
            )
            return
        dlg = Preview(parent, doc, self.db.sections(doc.id))
        dlg.view.find("【" + q["location"].split(" 至 ")[0] + "】")
        dlg.view.find(q["excerpt"].splitlines()[0][:60])
        dlg.exec()
        dlg.deleteLater()

    def review(self):
        _, _, _, score, response, feedback, raw = self.logs[self.history.currentRow()]
        self.details(
            json.loads(raw),
            f"我的作答  {response}\n\n评分  {score}/10\n\n{feedback}\n\n",
        )

    def clear_bank(self):
        catalogue = self.db.catalogue()
        term = next(t for c, _, t in catalogue if c == self.cid)
        scopes = {f"当前课程 · {self.course.currentText()}": [self.cid]}
        if term:
            scopes[f"整个学期 · {term}"] = [c for c, _, t in catalogue if t == term]
        scopes["全部课程"] = [c for c, _, _ in catalogue]
        choice, ok = QInputDialog.getItem(
            self, "清空题库", "选择清空范围", list(scopes), 0, False
        )
        if not ok:
            return
        ids = scopes[choice]
        size = sum(s[3] for cid in ids for s in self.db.sets(cid))
        if size and confirmed(
            self,
            f"清空「{choice}」的 {size} 道题、对应考题和作答记录？历史成绩将随之变化。此操作无法撤销，课程原件将保留。",
        ):
            self.db.clear_practice(ids)
            self.reload()

    def delete(self, action):
        if not self.items:
            return
        item = self.selected() if action == "one" else None
        if action == "one" and not item:
            return
        sid = self.sets.currentData()
        target = {
            "one": "选中题目",
            "set": f"本组 {len(self.items)} 题",
        }[action]
        if confirmed(
            self,
            f"删除{target}、对应考题和作答记录？历史成绩将随之变化。删除后无法恢复，课程原件将保留。",
        ):
            self.db.remove_items(self.cid, sid, item[0] if item else None)
            self.reload(sid)

    def reuse(self):
        if self.items:
            self.pattern.setPlainText(
                "\n".join(
                    f"{k} {len(list(g))}"
                    for k, g in groupby(q["kind"] for _, q in self.items)
                )
            )
            self.tabs.setCurrentIndex(0)

    def similar(self):
        item = self.selected()
        if item:
            q = item[1]
            self.pattern.setPlainText(q["kind"] + " 1")
            self.title.setText("同题型加练")
            self.focus.setText(q.get("concept", ""))
            self.tabs.setCurrentIndex(0)

    def save(self, title, items):
        sid = self.db.save_set(self.cid, title, items)
        self.reload(sid)
        self.tabs.setCurrentIndex(1)

    def load_paper(self):
        if self.host.imports.task:
            QMessageBox.information(self, "导入", "请等待知识库导入结束。")
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "选择试卷", "", "试卷 (" + " ".join("*" + k for k in READERS) + ")"
        )
        if not path:
            return
        parts = run_task(
            self, "本地解析试卷", lambda report, stop: read(Path(path), report)
        )
        if not parts:
            return
        text = "\n".join(t for _, t in parts)
        dlg = Paper(self, parse_paper(text), text)
        if dlg.exec():
            name = Path(path).stem
            if dlg.items:
                self.save(name, [{**q, "origin": name + " · 原题"} for q in dlg.items])
            else:
                self.pattern.setPlainText(dlg.blueprint)
                self.title.setText(name + " · 同题型练习")
        dlg.deleteLater()

    def create(self):
        try:
            kinds = plan(self.pattern.toPlainText())
        except ValueError as e:
            QMessageBox.warning(self, "题型与数量", str(e))
            return
        if self.host.imports.task:
            QMessageBox.information(self, "出题", "请等待资料导入结束。")
            return
        count = (len(kinds) + BATCH - 1) // BATCH
        if (
            QMessageBox.question(
                self,
                "生成练习",
                f"将按列表顺序生成 {len(kinds)} 题，最多请求云端 {count} 次。每批发送最多 6 段课程原文、题型、要求及已考考点，可能产生费用。确认继续？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return
        args = (
            self.db,
            self.host.cfg,
            self.cid,
            self.topic.currentData(),
            self.file.currentData(),
            kinds,
            self.focus.text().strip(),
            f"{self.difficulty.currentText()} · {self.language.currentText()} · {self.extra.text()}",
            self.policy.currentIndex() == 0,
        )
        items = run_task(
            self, "智能出题", lambda report, stop: generate(*args, report, stop)
        )
        if items:
            self.save(self.title.text().strip() or "自主练习", items)
