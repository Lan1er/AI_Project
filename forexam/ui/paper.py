"""Local question review before committing a paper or its blueprint."""

from itertools import groupby

from PySide6.QtWidgets import (
    QDialog,
    QHeaderView,
    QMessageBox,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from ..services.paper import plan, validate
from .widgets import button, label, row


class Paper(QDialog):
    def __init__(self, parent, rows, text):
        super().__init__(parent)
        self.setWindowTitle("核对试卷")
        self.resize(960, 620)
        v = QVBoxLayout(self)
        v.addWidget(label("核对题型与顺序", "head"))
        v.addWidget(
            label(
                "双击修改。每行一道题，选项用 | 分隔，答案可留空。请区分单选、多选并核对小问与答案。",
                "muted",
            )
        )
        self.original = QPlainTextEdit(text)
        self.original.setReadOnly(True)
        self.original.setMaximumHeight(125)
        v.addWidget(self.original)
        self.table = t = QTableWidget(0, 5)
        t.setHorizontalHeaderLabels(["题型", "题干", "选项", "答案", "解析"])
        t.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        t.setColumnWidth(2, 190)
        v.addWidget(t)
        for item in rows:
            self.insert(t.rowCount(), item)
        v.addWidget(
            row(
                button("插入一题", self.add),
                button("移除本行", self.remove),
                None,
                button("仅套用题型", lambda: self.finish(False), "outline"),
                button("原题入库", lambda: self.finish(True), "primary"),
            )
        )

    def insert(self, i, q):
        self.table.insertRow(i)
        for j, key in enumerate(("kind", "stem", "options", "answer", "explanation")):
            value = q.get(key, "")
            cell = QTableWidgetItem(
                " | ".join(value) if isinstance(value, list) else value
            )
            self.table.setItem(i, j, cell)

    def add(self):
        i = self.table.currentRow() + 1
        self.insert(i, {})
        self.table.setCurrentCell(i, 0)

    def remove(self):
        if self.table.currentRow() >= 0:
            self.table.removeRow(self.table.currentRow())

    def finish(self, save):
        items = []
        try:
            for i in range(self.table.rowCount()):
                kind, stem, opts, answer, why = [
                    self.table.item(i, j).text().strip() for j in range(5)
                ]
                if not kind or kind == "待确认":
                    raise ValueError(f"请确认第 {i + 1} 题的题型")
                item = {
                    "kind": kind,
                    "stem": stem,
                    "options": opts.split("|") if opts else [],
                    "answer": answer,
                    "explanation": why,
                }
                if save:
                    try:
                        item = validate(item, False)
                    except ValueError as exc:
                        raise ValueError(f"第 {i + 1} 题 {exc}") from None
                items.append(item)
            if not items:
                raise ValueError("请至少保留一道题")
            self.blueprint = "\n".join(
                f"{k} {len(list(g))}" for k, g in groupby(q["kind"] for q in items)
            )
            if not save:
                plan(self.blueprint)
        except ValueError as e:
            QMessageBox.warning(self, "请检查试卷", str(e))
            return
        self.items = items if save else []
        self.accept()
