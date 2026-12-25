"""Course-scoped exam, mistakes and learning reports."""

from collections import defaultdict
from datetime import date, timedelta

from PySide6.QtWidgets import (
    QFrame,
    QLineEdit,
    QListWidget,
    QProgressBar,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
)

from .exam import ExamPage
from .quiz import Quiz, rich, solution, statement
from .widgets import box, button, label, limited_combo, row, rule


class Study(QFrame):
    def __init__(self, host, index):
        super().__init__()
        self.host = host
        self.index = index
        self.db = host.library
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(14)
        self.course = limited_combo()
        for cid, name, term in self.db.catalogue():
            self.course.addItem(f"{term} / {name}" if term else name, cid)
        if not self.course.count():
            v.addWidget(label("先创建一门课，再到智能练习导入试卷或生成题目。", "head"))
            v.addWidget(button("新建课程", host.create, "primary"))
            v.addStretch()
            return
        self.course.setCurrentIndex(max(0, self.course.findData(host.course_id)))
        v.addWidget(row(label("课程"), self.course))
        self.body = v
        self.course.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.cid = self.course.currentData()
        if self.host.course_id != self.cid:
            self.host.course_id = self.cid
            self.host.topic_id = None
        if self.body.count() > 1:
            old = self.body.takeAt(1).widget()
            old.hide()
            old.deleteLater()
        card, v = box("card", pad=20, gap=13)
        self.body.addWidget(card, 1)
        self.section = {4: ExamPage, 5: Mistakes, 6: Report}[self.index](self, v)


class Mistakes:
    def __init__(self, page, v):
        self.page = page
        self.db = page.db
        self.filter = limited_combo()
        self.filter.addItems(["待复习", "已掌握", "全部错题"])
        self.find = QLineEdit()
        self.find.setClearButtonEnabled(True)
        self.find.setPlaceholderText("搜索题干、考点或题型")
        self.batch = button("重练列表", lambda: self.practice(True), "primary")
        v.addWidget(row(self.filter, self.find, self.batch))
        self.summary = label("", "muted")
        v.addWidget(self.summary)
        self.list = QListWidget()
        self.list.setMinimumHeight(100)
        self.list.currentRowChanged.connect(self.preview)
        self.list.itemDoubleClicked.connect(lambda: self.practice(False))
        v.addWidget(self.list, 1)
        self.mark = button("标为掌握", self.master, "outline")
        self.retry = button("重练此题", lambda: self.practice(False), "outline")
        v.addWidget(row(label("最近作答", "head"), None, self.mark, self.retry))
        self.detail = QTextBrowser()
        self.detail.setOpenLinks(False)
        self.detail.setMinimumHeight(130)
        v.addWidget(self.detail, 1)
        self.filter.currentIndexChanged.connect(self.populate)
        self.find.textChanged.connect(self.populate)
        self.reload()

    def reload(self):
        self.data = self.db.mistakes(self.page.cid)
        self.populate()

    def populate(self):
        self.list.clear()
        self.detail.clear()
        term = self.find.text().strip().casefold()
        self.rows = []
        for record in self.data:
            _, q, _, _, score, _, errors, done, title = record
            if self.filter.currentIndex() not in (int(done), 2):
                continue
            if (
                term
                not in " ".join(
                    [q["stem"], q["kind"], q.get("concept", ""), title]
                ).casefold()
            ):
                continue
            self.rows.append(record)
            self.list.addItem(
                f"{'已掌握' if done else '待复习'}  ·  {score}/10   ·   失分 {errors} 次    {q['kind']}    {' '.join(q['stem'].split())[:65]}"
            )
        self.summary.setText(
            f"共 {len(self.rows)} 题   ·   未满分自动收录，重练满分后转入已掌握。"
        )
        self.list.setCurrentRow(0)
        for control in (self.mark, self.retry, self.batch):
            control.setEnabled(bool(self.rows))
        if not self.rows:
            self.detail.setPlainText("没有符合条件的错题。")

    def preview(self, i):
        if i < 0:
            return
        _, q, _, answer, _, feedback, _, done, title = self.rows[i]
        self.mark.setText("移回待复习" if done else "标为掌握")
        self.detail.setHtml(
            rich(
                f"{title}\n\n{statement(q)}\n\n**最近作答**  {answer or '未答'}\n\n{feedback}\n\n{solution(q)}",
                self.page.host.cfg.dark,
            )
        )

    def master(self):
        i = self.list.currentRow()
        if i < 0:
            return
        qid, _, aid, _, _, _, _, done, _ = self.rows[i]
        self.db.mark_mastered(qid, aid, not done)
        self.reload()

    def practice(self, all_rows):
        rows = self.rows if all_rows else [self.rows[self.list.currentRow()]]
        dlg = Quiz(self.page, [(r[0], r[1]) for r in rows])
        dlg.exec()
        dlg.deleteLater()
        self.reload()


class Report:
    def __init__(self, page, v):
        self.page = page
        self.period = limited_combo()
        for days in (7, 30, 0):
            self.period.addItem(f"近 {days} 天" if days else "全部时间", days)
        self.period.setCurrentIndex(2)
        v.addWidget(
            row(
                label("学习概览", "head"),
                None,
                self.period,
                button("去复习", lambda: page.host.navigate(5), "outline"),
            )
        )
        self.view = v
        self.period.currentIndexChanged.connect(self.render)
        self.render()

    def render(self):
        if self.view.count() > 1:
            old = self.view.takeAt(1).widget()
            old.hide()
            old.deleteLater()
        body, v = box(gap=11)
        self.view.addWidget(body, 1)
        db = self.page.db
        rows = db.activity(self.page.cid, self.period.currentData())
        groups = defaultdict(list)
        daily = defaultdict(list)
        for day, _, kind, score, _ in rows:
            groups[kind].append(score)
            daily[day].append(score)

        def rate(data):
            return f"{sum(data) * 10 / len(data):.1f}%" if data else "—"

        metrics = []
        for caption, value in [
            ("已评分作答", len(rows)),
            ("不同题目", len({r[1] for r in rows})),
            ("得分率", rate([r[3] for r in rows])),
            ("学习天数", len(daily)),
        ]:
            card, b = box("metric", pad=12, gap=3)
            b.addWidget(label(str(value), "head"))
            b.addWidget(label(caption, "muted"))
            metrics.append(card)
        v.addWidget(row(*metrics))
        count = sum(r[4] is not None for r in rows)
        pending = sum(r[5] - r[6] for r in db.exams(self.page.cid) if r[4] is not None)
        v.addWidget(
            label(
                f"练习 {len(rows) - count} 次   ·   考试作答 {count} 次   ·   全课程待批 {pending} 题（未计分）",
                "muted",
            )
        )
        v.addWidget(rule())
        v.addWidget(label("近七天作答量", "head"))
        week = [date.today() - timedelta(days=i) for i in reversed(range(7))]
        peak = max(1, max(len(daily[d.isoformat()]) for d in week))
        cols = []
        for day in week:
            n = len(daily[day.isoformat()])
            col, b = box(gap=5)
            b.addWidget(label(f"{n} 次", "small"))
            bar = QProgressBar()
            bar.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            bar.setRange(0, peak)
            bar.setValue(n)
            bar.setTextVisible(False)
            bar.setFixedHeight(9)
            b.addWidget(bar)
            b.addWidget(label(day.strftime("%m/%d"), "muted"))
            cols.append(col)
        v.addWidget(row(*cols))
        v.addWidget(label("题型得分率 · 从低到高", "head"))
        table = QListWidget()
        for kind, data in sorted(
            groups.items(), key=lambda kv: sum(kv[1]) / len(kv[1])
        ):
            table.addItem(
                f"{kind}      {rate(data)}      ·      {len(data)} 次作答      ·      满分 {data.count(10)} 次"
            )
        if not rows:
            table.addItem("还没有已评分记录，完成一次练习或考试后即可查看。")
        v.addWidget(table, 1)
        v.addWidget(
            label(
                "按每次已评分作答统计，含重练和练习复核。得分率为总得分除以总满分。",
                "muted",
            )
        )
