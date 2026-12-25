"""Practice one question or a whole saved set."""

from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QInputDialog,
    QMessageBox,
    QPlainTextEdit,
    QRadioButton,
    QTextBrowser,
    QVBoxLayout,
)

from ..graphs.practice import grade, local_score
from ..services.paper import LETTERS
from .formulas import prepare
from .index_tasks import run_task
from .transcript import MARKDOWN
from .widgets import button, label, row


def rich(text, dark):
    body, images = prepare(text, dark)
    result = MARKDOWN.render(body)
    for key, image in images.items():
        result = result.replace(key, image)
    return result


def statement(q):
    return q["stem"] + "".join(
        f"\n\n**{k}.** {v}" for k, v in zip(LETTERS, q["options"], strict=False)
    )


def solution(q):
    return "\n\n".join(
        filter(
            None,
            [
                "参考答案  " + (q["answer"] or "未提供"),
                q["explanation"],
                q.get("concept", ""),
                q.get("origin", ""),
                q.get("excerpt", ""),
            ],
        )
    )


class Quiz(QDialog):
    def __init__(self, parent, items):
        super().__init__(parent)
        self.setWindowTitle("练习")
        self.resize(760, 650)
        self.host = parent.host
        self.items = items
        self.responses = {}
        self.scores = {}
        self.position = 0
        self.layout_box = QVBoxLayout(self)
        self.layout_box.setContentsMargins(22, 22, 22, 22)
        self.render()

    def render(self):
        v = self.layout_box
        while v.count():
            w = v.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        qid, q = self.items[self.position]
        self.qid = qid
        self.q = q
        v.addWidget(
            row(
                label(f"{self.position + 1} / {len(self.items)}", "head"),
                label(q["kind"], "pill"),
                None,
                label(
                    f"已作答 {len(self.scores)} 题  ·  得分 {sum(x[1] for x in self.scores.values())} / {len(self.items) * 10}",
                    "muted",
                ),
            )
        )
        finished = qid in self.scores
        self.view = QTextBrowser()
        self.view.setOpenLinks(False)
        body = statement(q)
        if finished:
            _, score, feedback = self.scores[qid]
            body += f"\n\n---\n\n**本题 {score} / 10**\n\n{feedback}\n\n" + solution(q)
        self.view.setHtml(rich(body, self.host.cfg.dark))
        v.addWidget(self.view, 1)
        value = self.responses.get(qid, "")
        if q["options"]:
            group = QButtonGroup(self.view)
            group.setExclusive(q["kind"] in ("单选题", "判断题"))
            self.options = []
            for letter in LETTERS[: len(q["options"])]:
                opt = (QRadioButton if group.exclusive() else QCheckBox)(letter)
                group.addButton(opt)
                opt.setChecked(letter in value)
                opt.setEnabled(not finished)
                self.options.append(opt)
            v.addWidget(row(*self.options, None))
        else:
            self.input = QPlainTextEdit(value)
            self.input.setMaximumHeight(108)
            self.input.setReadOnly(finished)
            self.input.setPlaceholderText("填写你的答案或计算过程")
            v.addWidget(self.input)
        self.note = label("", "muted")
        self.note.setWordWrap(True)
        v.addWidget(self.note)
        back = button("上一题", lambda: self.move(-1), "outline")
        back.setEnabled(self.position > 0)
        nxt = button(
            "下一题" if self.position + 1 < len(self.items) else "结束练习",
            lambda: self.move(1),
            "outline",
        )
        if finished:
            actions = [
                button("修正得分", self.adjust),
                button("AI 复核", lambda: self.submit(True), "outline"),
            ]
        else:
            local = local_score(q, "") is not None
            self.note.setText(
                "本地自动批改"
                if local
                else "AI 批改将发送题目、参考解析、来源摘录和你的作答，可能产生费用。"
            )
            actions = [
                button("提交答案" if local else "提交 AI 批改", self.submit, "primary")
            ]
        v.addWidget(row(back, None, *actions, nxt))

    def capture(self):
        self.responses[self.qid] = (
            "".join(w.text() for w in self.options if w.isChecked())
            if self.q["options"]
            else self.input.toPlainText().strip()
        )

    def move(self, direction):
        self.capture()
        if self.position + direction == len(self.items):
            if (
                len(self.scores) < len(self.items)
                and QMessageBox.question(
                    self, "结束练习", "未提交的答案将丢弃，确认结束？"
                )
                != QMessageBox.Yes
            ):
                return
            self.accept()
            return
        self.position += direction
        self.render()

    def submit(self, review=False):
        self.capture()
        value = self.responses[self.qid]
        if not value or len(value) > 6000:
            self.note.setText("请先作答，答案不超过 6000 字。")
            return
        result = None if review else local_score(self.q, value)
        if result is None:
            if (
                review
                and QMessageBox.question(
                    self,
                    "AI 复核",
                    "将发送本题、解析、摘录和作答并新增一次评分记录，继续？",
                )
                != QMessageBox.Yes
            ):
                return
            cfg, q = self.host.cfg, self.q
            result = run_task(
                self,
                "AI 批改",
                lambda report, stop: grade(cfg, q, value, stop),
            )
        if result is not None:
            aid = self.host.library.record(self.qid, value, *result)
            self.scores[self.qid] = (aid, *result)
            self.render()

    def adjust(self):
        aid, score, feedback = self.scores[self.qid]
        result, ok = QInputDialog.getInt(self, "修正得分", "本题得分", score, 0, 10)
        if ok:
            self.host.library.rescore(aid, result)
            self.scores[self.qid] = (aid, result, feedback)
            self.render()
