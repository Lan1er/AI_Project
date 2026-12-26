"""Local OCR, explicit review and scoped assistance."""

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QFileDialog, QPlainTextEdit, QTextBrowser

from ..graphs.practice import MODES, solve
from ..graphs.qa import MODES as POLICIES
from ..ingestion.readers import read, recognize
from ..storage.chats import Scope
from .index_tasks import run_task
from .quiz import rich
from .widgets import button, label, limited_combo, row


class Input(QPlainTextEdit):
    image = Signal(QImage)

    def canInsertFromMimeData(self, data):
        return data.hasImage() or super().canInsertFromMimeData(data)

    def insertFromMimeData(self, data):
        if data.hasImage():
            self.image.emit(QImage(data.imageData()))
        else:
            super().insertFromMimeData(data)


def screenshot(image):
    from PIL.ImageQt import fromqimage

    return recognize(fromqimage(image))


class Solver:
    def __init__(self, page, v):
        self.page = page
        self.method = limited_combo()
        self.method.addItems(list(MODES))
        self.policy = limited_combo()
        for k, name in POLICIES.items():
            self.policy.addItem(name, k)
        v.addWidget(
            row(
                self.method,
                self.policy,
                button("打开图片", self.open, "outline"),
                button("粘贴截图", self.paste, "outline"),
            )
        )
        self.input = Input()
        self.input.setPlaceholderText(
            "输入题目，或 Ctrl+V 粘贴截图。检查作答时请一并填写你的答案。"
        )
        self.input.image.connect(self.ocr)
        self.input.setFixedHeight(112)
        v.addWidget(self.input)
        self.note = label(
            "图片仅在本机识别，请核对公式。解题调用云端，英文补查可能再请求一次。",
            "muted",
        )
        self.note.setWordWrap(True)
        v.addWidget(row(self.note, button("发送解题", self.send, "primary")))
        self.result = ""
        self.view = QTextBrowser()
        self.view.setOpenLinks(False)
        self.view.setPlaceholderText(
            "云端模型将收到题目文字和匹配的课程摘录。资料范围使用上方课程和主题，自由问答不检索资料。"
        )
        self.view.setMinimumHeight(125)
        v.addWidget(self.view, 1)

    def recolor(self):
        if self.result:
            self.view.setHtml(rich(self.result, self.page.host.cfg.dark))

    def open(self):
        path, _ = QFileDialog.getOpenFileName(
            self.page, "选择题目图片", "", "图片 (*.png *.jpg *.jpeg)"
        )
        if path:
            self.ocr(Path(path))

    def paste(self):
        self.ocr(QApplication.clipboard().image())

    def ocr(self, image):
        if isinstance(image, QImage) and image.isNull():
            self.note.setText("剪贴板里没有图片。")
            return
        if self.page.host.imports.task:
            self.note.setText("请等待资料导入完成。")
            return
        result = run_task(
            self.page,
            "本地 OCR",
            lambda report, stop: (
                read(image, report)[0][1]
                if isinstance(image, Path)
                else screenshot(image)
            ),
        )
        if result:
            self.input.appendPlainText(result)
            self.note.setText("已填入识别文字，尚未发送。请检查公式、数字及图表条件。")
        else:
            self.note.setText("未识别到文字，请手动输入。")

    def send(self):
        page = self.page
        host = page.host
        question = self.input.toPlainText().strip()
        if not 1 <= len(question) <= 6000 or host.imports.task:
            self.note.setText("请等待导入结束，并输入 1 至 6000 字的题目。")
            return
        mode = self.policy.currentData()
        scope = (
            Scope(None, None, mode)
            if mode == "free"
            else Scope(page.cid, page.topic.currentData(), mode)
        )
        method = self.method.currentText()
        turn = run_task(
            page,
            "AI 解题",
            lambda report, stop: solve(
                host.library, host.cfg, scope, question, method, report, stop
            ),
        )
        if turn:
            turn.notice = " · ".join(filter(None, [method, turn.notice]))
            host.library.save_turn(scope, None, turn)
            refs = "\n\n".join(
                f"[{n}] {r['source']} · {r['location']}"
                for n, r in enumerate(turn.refs, 1)
            )
            self.result = turn.answer + "\n\n" + refs
            self.recolor()
            self.note.setText("已保存，可在 AI 问答的相同范围和模式下查看出处及追问。")
