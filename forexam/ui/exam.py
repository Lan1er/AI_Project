"""Timed answer sheet and post-submission review."""

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QInputDialog,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QRadioButton,
    QSpinBox,
    QTextBrowser,
    QVBoxLayout,
)

from ..graphs.practice import grade
from ..services.paper import LETTERS
from ..storage.exams import timestamp
from .index_tasks import run_task
from .quiz import rich, solution, statement
from .widgets import box, button, label, limited_combo, row


class PaperDialog(QDialog):
    def __init__(self, parent, record):
        super().__init__(parent)
        self.host = parent.host
        self.db = self.host.library
        self.eid, title, _, self.deadline, submitted, *_ = record
        self.setWindowTitle(title)
        self.resize(880, 660)
        self.running = submitted is None
        self.items = self.db.paper(self.eid)
        self.pos = 0
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 22, 22, 22)
        v.setSpacing(14)
        self.summary = label("", "head")
        self.clock = label("", "pill")
        v.addWidget(row(self.summary, None, self.clock))
        body, h = box(horizontal=True, gap=16)
        self.sheet = QListWidget()
        self.sheet.setFixedWidth(164)
        h.addWidget(self.sheet)
        right, self.panel = box(gap=12)
        h.addWidget(right, 1)
        v.addWidget(body, 1)
        for _ in self.items:
            self.sheet.addItem("")
        self.sheet.currentRowChanged.connect(self.show_question)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.sheet.setCurrentRow(0)
        if self.running:
            self.timer.start(500)
            self.tick()

    def tick(self):
        remaining = self.deadline - timestamp()
        if remaining <= 0:
            self.finish()
        else:
            self.clock.setText(f"剩余 {remaining // 60:02}:{remaining % 60:02}")

    def update_sheet(self):
        total = len(self.items)
        answered = graded = score = 0
        for i, item in enumerate(self.items):
            answered += bool(item.response.strip())
            graded += item.score is not None
            score += item.score or 0
            if self.running:
                state = "已答" if item.response.strip() else "未答"
            else:
                state = "待批" if item.score is None else f"{item.score} / 10"
            self.sheet.item(i).setText(
                f"{i + 1:02}   {state}" + ("   ★" if item.marked else "")
            )
        if self.running:
            self.summary.setText(f"已答 {answered} / {total}   ·   自动保存")
        else:
            self.summary.setText(
                f"已得 {score} / {10 * total} 分   ·   待批 {total - graded} 题"
            )
            self.clock.setText("已交卷")

    def show_question(self, i):
        if i < 0:
            return
        self.pos = i
        item = self.items[i]
        q = item.question
        v = self.panel
        while v.count():
            w = v.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        header = row(label(f"第 {i + 1} 题", "head"), label(q["kind"], "pill"), None)
        if self.running:
            self.mark = QCheckBox("标记复查")
            self.mark.setChecked(item.marked)
            header.layout().addWidget(self.mark)
        v.addWidget(header)
        view = QTextBrowser()
        view.setOpenLinks(False)
        content = statement(q)
        if not self.running:
            content += (
                f"\n\n---\n\n**我的作答**  {item.response or '未答'}\n\n{item.feedback}\n\n"
                + solution(q)
            )
        view.setHtml(rich(content, self.host.cfg.dark))
        v.addWidget(view, 1)
        back = button("上一题", lambda: self.sheet.setCurrentRow(i - 1), "outline")
        nxt = button("下一题", lambda: self.sheet.setCurrentRow(i + 1), "outline")
        back.setEnabled(i > 0)
        nxt.setEnabled(i + 1 < len(self.items))
        if self.running:
            if q["options"]:
                group = QButtonGroup(view)
                group.setExclusive(q["kind"] in ("单选题", "判断题"))
                self.options = []
                for letter in LETTERS[: len(q["options"])]:
                    b = (QRadioButton if group.exclusive() else QCheckBox)(letter)
                    group.addButton(b)
                    b.setChecked(letter in item.response)
                    b.clicked.connect(self.save)
                    self.options.append(b)
                v.addWidget(row(*self.options, None))
            else:
                self.input = QPlainTextEdit(item.response)
                self.input.setPlaceholderText("输入答案或解题过程")
                self.input.setMaximumHeight(138)
                self.input.textChanged.connect(self.save)
                v.addWidget(self.input)
            self.mark.toggled.connect(self.save)
            note = label("退出后继续计时，到时自动交卷。未作答计 0 分。", "muted")
            v.addWidget(note)
            actions = [
                button("暂时退出", self.reject),
                button("交卷", self.confirm, "primary"),
            ]
        else:
            actions = [
                button("手动评分", self.manual, "outline"),
                button("AI 批改", self.ai, "primary"),
            ]
        v.addWidget(row(back, nxt, None, *actions))
        self.update_sheet()

    def save(self):
        if not self.running:
            return
        item = self.items[self.pos]
        text = (
            "".join(b.text() for b in self.options if b.isChecked())
            if item.question["options"]
            else self.input.toPlainText()
        )
        if self.db.draft(self.eid, item.qid, text, self.mark.isChecked()):
            item.response = text
            item.marked = self.mark.isChecked()
            self.update_sheet()
        else:
            self.finish()

    def confirm(self):
        unanswered = sum(not item.response.strip() for item in self.items)
        if (
            QMessageBox.question(
                self,
                "确认交卷",
                f"还有 {unanswered} 题未作答。交卷后不能修改答案，确认提交？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            == QMessageBox.Yes
        ):
            self.finish()

    def finish(self):
        if not self.running:
            return
        self.db.submit_exam(self.eid)
        self.timer.stop()
        self.running = False
        self.refresh()

    def refresh(self):
        self.items = self.db.paper(self.eid)
        self.show_question(self.pos)

    def manual(self):
        item = self.items[self.pos]
        points, ok = QInputDialog.getInt(
            self, "手动评分", "本题得分（覆盖原分数）", item.score or 0, 0, 10
        )
        if ok:
            self.db.grade_exam(self.eid, item.qid, points, "手动评分")
            self.refresh()

    def ai(self):
        item = self.items[self.pos]
        if not item.response.strip():
            QMessageBox.information(self, "AI 批改", "未作答的题目无需 AI 批改。")
            return
        if (
            QMessageBox.question(
                self,
                "AI 批改",
                "将发送本题、参考解析、来源摘录和作答至云端。可能产生费用，成功后覆盖本题评分。继续？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return
        cfg = self.host.cfg
        result = run_task(
            self,
            "AI 批改",
            lambda report, stop: grade(cfg, item.question, item.response, stop),
        )
        if result is not None:
            self.db.grade_exam(self.eid, item.qid, *result)
            self.refresh()


def stepper(field):
    field.setButtonSymbols(QSpinBox.NoButtons)
    minus = button("−", field.stepDown, "smallAction")
    plus = button("＋", field.stepUp, "smallAction")
    for control in (minus, plus):
        control.setAutoRepeat(True)
        control.setFixedWidth(24)
    group = row(minus, field, plus)
    group.layout().setSpacing(2)
    return group


class ExamPage:
    def __init__(self, page, v):
        self.page = page
        self.db = page.host.library
        self.cid = page.cid
        self.source = limited_combo()
        self.source.addItem("全部题组 · 综合模拟", None)
        for sid, title, created, n in self.db.sets(self.cid):
            self.source.addItem(f"{title} · {n} 题 · {created}", sid)
        self.minutes = QSpinBox()
        self.minutes.setRange(1, 300)
        self.minutes.setValue(60)
        self.minutes.setSuffix(" 分钟")
        self.count = QSpinBox()
        self.count.setSpecialValueText("全部")
        self.shuffle = QCheckBox("打乱顺序")
        self.source.currentIndexChanged.connect(self.limit)
        self.limit()
        self.start = button("开始考试", self.begin, "primary")
        v.addWidget(
            row(
                label("选择试卷", "head"),
                self.source,
                button("前往题库", page.host.open_bank, "outline"),
            )
        )
        v.addWidget(
            row(
                label("时长"),
                stepper(self.minutes),
                label("随机抽题"),
                stepper(self.count),
                self.shuffle,
                None,
                self.start,
            )
        )
        note = label(
            "每题 10 分。交卷后自动批改有标准答案的客观题，其他题可手动或逐题 AI 批改。",
            "muted",
        )
        self.note = note
        self.instructions = note.text()
        note.setWordWrap(True)
        v.addWidget(note)
        self.open = button("查看试卷", self.review, "outline")
        v.addWidget(row(label("考试记录", "head"), None, self.open))
        self.empty = label(
            "还没有考试记录。交卷后可在这里查看成绩、答案和解析。", "muted"
        )
        v.addWidget(self.empty, 1)
        self.history = QListWidget()
        self.history.itemDoubleClicked.connect(self.review)
        v.addWidget(self.history, 1)
        self.expiry = QTimer(self.history)
        self.expiry.setSingleShot(True)
        self.expiry.timeout.connect(self.reload)
        self.reload()

    def limit(self):
        size = sum(
            n
            for sid, _, _, n in self.db.sets(self.cid)
            if self.source.currentData() in (None, sid)
        )
        self.count.setRange(0, size)
        self.count.setValue(0)

    def reload(self):
        self.expiry.stop()
        self.history.clear()
        self.records = self.db.exams(self.cid)
        self.active = next((r for r in self.records if r[4] is None), None)
        if self.active:
            self.expiry.start(max(1, self.active[3] - timestamp()) * 1000)
        for _, title, date, _, submitted, n, graded, score in self.records:
            state = (
                "进行中"
                if submitted is None
                else f"{score}/{n * 10} 分"
                + (f" · {n - graded} 待批" if graded < n else "")
            )
            self.history.addItem(f"{date}    {state}    {title} · {n} 题")
        self.history.setCurrentRow(0)
        self.open.setEnabled(bool(self.records))
        self.start.setText("继续考试" if self.active else "开始考试")
        self.empty.setVisible(not self.records)
        self.history.setVisible(bool(self.records))
        ready = self.count.maximum() > 0
        self.start.setEnabled(bool(self.active) or ready)
        self.note.setText(
            self.instructions
            if ready or self.active
            else "题库为空。请前往题库，导入试卷或生成练习后再开始考试。"
        )
        for control in (
            self.source,
            self.minutes.parentWidget(),
            self.count.parentWidget(),
            self.shuffle,
        ):
            control.setEnabled(ready and not self.active)

    def begin(self):
        if self.active:
            self.launch(self.active)
            return
        try:
            eid = self.db.start_exam(
                self.cid,
                self.source.currentData(),
                self.minutes.value(),
                self.count.value(),
                self.shuffle.isChecked(),
            )
        except ValueError as exc:
            QMessageBox.information(self.page, "开始考试", str(exc))
            return
        self.launch(next(r for r in self.db.exams(self.cid) if r[0] == eid))

    def review(self):
        i = self.history.currentRow()
        if i >= 0:
            self.launch(self.records[i])

    def launch(self, record):
        self.expiry.stop()
        dlg = PaperDialog(self.page, record)
        dlg.exec()
        dlg.deleteLater()
        self.reload()
