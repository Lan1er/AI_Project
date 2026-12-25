from PySide6.QtGui import QTextCursor, QTextDocument
from PySide6.QtWidgets import QDialog, QLineEdit, QPlainTextEdit, QVBoxLayout

from .widgets import button, label, row


class Preview(QDialog):
    def __init__(self, parent, doc, parts):
        super().__init__(parent)
        self.setWindowTitle("解析预览")
        self.resize(780, 600)
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 24, 24, 24)
        v.setSpacing(16)
        name = label(doc.name, "head")
        name.setWordWrap(True)
        v.addWidget(name)
        self.find = QLineEdit()
        self.find.setPlaceholderText("查找解析文字，按 Enter 查看下一处")
        self.find.setClearButtonEnabled(True)
        self.find.textChanged.connect(self.reset_search)
        self.find.returnPressed.connect(lambda: self.jump(1))
        self.position = label("", "muted")
        back = button("上一处", lambda: self.jump(-1), "outline")
        nxt = button("下一处", lambda: self.jump(1), "outline")
        for b in (back, nxt):
            b.setAutoDefault(False)
        v.addWidget(row(self.find, self.position, back, nxt))
        self.view = QPlainTextEdit()
        self.view.setReadOnly(True)
        self.view.setPlainText(
            "\n\n".join(
                f"【{loc}】\n{text or '此处未提取到文字'}" for loc, text in parts
            )
        )
        v.addWidget(self.view)
        close = button("关闭", self.accept, "primary")
        close.setAutoDefault(False)
        v.addWidget(
            row(
                label(f"解析文本   ·   {doc.chars:,} 字", "muted"),
                None,
                close,
            )
        )
        self.reset_search("")

    def reset_search(self, query):
        self.view.moveCursor(QTextCursor.Start)
        self.position.clear()
        if query:
            self.jump(1)

    def jump(self, step):
        query = self.find.text()
        if not query:
            self.find.setFocus()
            return
        flags = QTextDocument.FindBackward if step < 0 else QTextDocument.FindFlags()
        if not self.view.find(query, flags):
            self.view.moveCursor(QTextCursor.End if step < 0 else QTextCursor.Start)
            if not self.view.find(query, flags):
                self.position.setText("未找到")
                return
        self.position.setText(f"第 {self.view.textCursor().blockNumber() + 1} 行")
