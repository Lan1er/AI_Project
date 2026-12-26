from urllib.parse import urlsplit

from PySide6.QtCore import Qt, QThreadPool, Signal, Slot
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QMessageBox,
    QPlainTextEdit,
    QTextBrowser,
    QVBoxLayout,
)

from ..graphs.qa import MODES
from ..storage.chats import Scope
from .art import svg
from .chat_worker import ChatTask
from .knowledge import confirmed
from .preview import Preview
from .transcript import render, user
from .widgets import Picker, box, button, label, limited_combo, row, rule


class Composer(QPlainTextEdit):
    submit = Signal()

    def keyPressEvent(self, e):
        if (
            e.key() in (Qt.Key_Enter, Qt.Key_Return)
            and not e.modifiers()
            and not e.isAutoRepeat()
            and not self.isReadOnly()
        ):
            self.submit.emit()
        else:
            super().keyPressEvent(e)


class Chat(QFrame):
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.db = host.library
        self.task = None
        self.turns = []
        self.chat_id = None
        self.mode = Picker()
        self.mode.setMinimumWidth(145)
        for key, name in MODES.items():
            self.mode.addItem(name, key)
        self.mode.setToolTip(
            "严格资料仅接受带出处的回答。资料优先允许标明的模型补充。自由问答不读取课程。"
        )
        self.course = limited_combo()
        self.topic = limited_combo()
        courses = self.db.catalogue()
        for cid, name, term in courses:
            self.course.addItem(f"{term} / {name}" if term else name, cid)
        if not courses:
            self.course.addItem("暂无课程")
        self.course.setCurrentIndex(max(0, self.course.findData(host.course_id)))
        self.mode.setCurrentIndex(max(0, self.mode.findData(host.chat_mode)))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        self.filters = row(self.course, self.topic, self.mode)
        layout.addWidget(self.filters)
        panel, v = box("card", pad=17, gap=9)
        self.history = limited_combo()
        self.remove = button("删除", self.delete)
        self.new = button(" 新对话", self.new_chat, "outline", "plus")
        self.tools = row(self.history, self.new, self.remove)
        v.addWidget(self.tools)
        v.addWidget(rule())
        self.view = QTextBrowser()
        self.view.setObjectName("messages")
        self.view.setOpenLinks(False)
        self.view.setOpenExternalLinks(False)
        self.view.anchorClicked.connect(self.open_source)
        v.addWidget(self.view, 1)
        self.welcome, empty = box(gap=12)
        empty.addStretch()
        logo = label("")
        logo.setPixmap(
            svg(
                '<rect width="56" height="56" rx="18" fill="#edeaff"/><path d="M13 16Q20 14 27 19V41Q20 36 13 38Z M29 19Q36 14 43 16V38Q36 36 29 41Z" fill="#6956dc"/><path d="M44 3Q44 10 51 11Q44 12 44 19Q43 12 36 11Q43 10 44 3" fill="#f7ad3d"/>',
                56,
                56,
            )
        )
        empty.addWidget(logo, 0, Qt.AlignCenter)
        self.guide = label("", "head")
        self.detail = label("", "muted")
        self.detail.setWordWrap(True)
        self.detail.setAlignment(Qt.AlignCenter)
        empty.addWidget(self.guide, 0, Qt.AlignCenter)
        empty.addWidget(self.detail)
        self.open_library = button("前往知识库", lambda: host.navigate(1), "outline")
        self.prompts = row(
            *[
                button(
                    title, lambda _, text=prompt: self.insert_prompt(text), "outline"
                )
                for title, prompt in [
                    ("解释概念", "请用通俗的语言解释这个概念，并举一个例子："),
                    ("比较异同", "请从定义和应用场景两方面比较以下概念："),
                    ("梳理考点", "请列出重点、易错点和自测问题，范围是："),
                ]
            ]
        )
        empty.addWidget(self.prompts, 0, Qt.AlignCenter)
        empty.addWidget(self.open_library, 0, Qt.AlignCenter)
        empty.addStretch()
        v.addWidget(self.welcome, 1)
        self.note = label("", "muted")
        self.note.setWordWrap(True)
        self.again = button("重新生成", self.retry, "smallAction")
        self.copy = button("复制回答", self.copy_answer, "smallAction")
        self.actions = row(self.note, self.again, self.copy)
        self.actions.layout().setStretch(0, 1)
        v.addWidget(self.actions)
        self.input = Composer()
        self.input.setObjectName("composer")
        self.input.setFixedHeight(78)
        self.input.setPlaceholderText("输入问题，Enter 发送，Shift + Enter 换行")
        self.input.submit.connect(self.send)
        v.addWidget(self.input)
        self.disclosure = label("", "muted")
        self.disclosure.setWordWrap(True)
        self.go = button("发送", self.send, "primary", "arrow", "white")
        self.go.setMinimumWidth(104)
        footer = row(self.disclosure, self.go)
        footer.layout().setStretch(0, 1)
        v.addWidget(footer)
        layout.addWidget(panel, 1)
        self.course.currentIndexChanged.connect(self.switch_course)
        self.topic.currentIndexChanged.connect(self.switch_scope)
        self.mode.currentIndexChanged.connect(self.switch_scope)
        self.history.currentIndexChanged.connect(self.restore)
        self.switch_course(initial=True)

    def switch_course(self, *_, initial=False):
        self.topic.blockSignals(True)
        self.topic.clear()
        self.topic.addItem("全部主题", None)
        self.topic.addItem("未分类", 0)
        for tid, name in self.db.topics(self.course.currentData()):
            self.topic.addItem(name, tid)
        if initial:
            self.topic.setCurrentIndex(max(0, self.topic.findData(self.host.topic_id)))
        self.topic.blockSignals(False)
        self.switch_scope()

    def switch_scope(self):
        mode = self.mode.currentData()
        free = mode == "free"
        self.host.chat_mode = mode
        self.course.setEnabled(not free and self.course.currentData() is not None)
        self.topic.setEnabled(self.course.isEnabled())
        self.host.course_id = self.course.currentData()
        self.host.topic_id = self.topic.currentData()
        self.scope = Scope(
            None if free else self.host.course_id,
            None if free else self.host.topic_id,
            mode,
        )
        dest = urlsplit(self.host.cfg.endpoint).hostname
        self.disclosure.setText(
            f"{dest}  ·  发送问题、近期对话"
            + ("，不读取资料" if free else "及匹配的资料片段")
            + (
                "，英文检索可能多请求一次"
                if not free and self.host.cfg.english_search
                else ""
            )
        )
        self.disclosure.setToolTip(
            f"当前模型：{self.host.cfg.model}。最多附带近期 4 轮对话和 5 段匹配原文。"
        )
        self.reload()

    def reload(self, select=None):
        self.history.blockSignals(True)
        self.history.clear()
        for cid, title in self.db.chats(self.scope):
            self.history.addItem(title, cid)
        self.history.addItem("新对话", None)
        self.history.setCurrentIndex(
            0 if select is None else max(0, self.history.findData(select))
        )
        self.history.blockSignals(False)
        self.restore()

    def restore(self):
        self.chat_id = self.history.currentData()
        self.turns = self.db.transcript(self.chat_id)
        self.input.clear()
        self.render()

    def new_chat(self):
        self.history.setCurrentIndex(self.history.count() - 1)
        self.input.setFocus()

    def delete(self):
        if self.chat_id and confirmed(
            self, "删除当前对话和全部问答记录？课程资料不会改变。"
        ):
            self.db.delete_chat(self.chat_id)
            self.reload()

    def insert_prompt(self, prompt):
        cursor = self.input.textCursor()
        cursor.movePosition(QTextCursor.Start)
        cursor.insertText(prompt)
        self.input.moveCursor(QTextCursor.End)
        self.input.setFocus()

    def recolor(self):
        scroll = self.view.verticalScrollBar()
        position = scroll.value()
        self.view.setHtml(render(self.turns, self.host.cfg.dark))
        scroll.setValue(position)

    def render(self):
        active = bool(self.turns)
        self.view.setVisible(active)
        self.welcome.setVisible(not active)
        self.copy.setVisible(active)
        self.again.setVisible(active)
        self.remove.setEnabled(active)
        free = self.scope.mode == "free"
        missing = not free and self.scope.course is None
        self.prompts.setVisible(not missing)
        self.open_library.setVisible(not free)
        self.guide.setText(
            "先准备课程资料"
            if missing
            else "想了解什么？"
            if free
            else "围绕这门课提问"
        )
        self.detail.setText(
            "新建课程并更新索引，或选择自由问答。"
            if missing
            else {
                "strict": "仅依据所选资料回答。点击回答中的编号，可查看对应原文。",
                "prefer": "优先引用课程资料，超出资料的内容会标为模型补充。",
                "free": "直接与云端模型对话，此模式不会检索你的课程资料。",
            }[self.scope.mode]
        )
        self.note.setText("")
        self.view.setHtml(render(self.turns, self.host.cfg.dark))
        self.view.moveCursor(QTextCursor.End)

    def copy_answer(self):
        QApplication.clipboard().setText(self.turns[-1].answer)
        self.note.setText("已复制回答")

    def retry(self):
        if self.turns and not self.task:
            self.begin(self.turns[-1].question, True)

    def send(self):
        if self.task:
            self.cancel()
            return
        question = self.input.toPlainText().strip()
        if question:
            self.begin(question, False)

    def begin(self, question, retry):
        if self.host.imports.task:
            self.note.setText("请等待当前导入任务结束。")
            return
        if self.scope.course is None and self.scope.mode != "free":
            self.note.setText("请先添加课程或切换到自由问答。")
            return
        if len(question) > 6000:
            self.note.setText("问题过长，请分成不超过 6000 字的多次提问。")
            return
        self.retrying = retry
        self.question = question
        history = self.turns[:-1] if retry else self.turns
        self.task = ChatTask(self.db, self.host.cfg, self.scope, question, history)
        self.task.signals.stage.connect(self.note.setText)
        self.task.signals.delta.connect(self.delta)
        self.task.signals.done.connect(self.finish)
        self.busy(True)
        if not retry:
            self.input.clear()
        self.welcome.hide()
        self.view.show()
        self.note.setText("正在准备回答…")
        self.view.setHtml(
            render(history, self.host.cfg.dark)
            + user(question, self.host.cfg.dark)
            + '<p style="color:#8474ee"><b>ForExam</b></p><p>&#8203;</p>'
        )
        self.view.moveCursor(QTextCursor.End)
        QThreadPool.globalInstance().start(self.task)

    def busy(self, active):
        self.host.chat_running = active
        for control in [
            self.filters,
            self.tools,
            self.again,
            self.copy,
            self.host.theme_button,
            *self.host.nav,
        ]:
            control.setEnabled(not active)
        self.input.setReadOnly(active)
        self.go.setEnabled(True)
        self.go.setText("停止" if active else "发送")

    def cancel(self):
        if self.task:
            self.task.stop.set()
            self.go.setEnabled(False)
            self.note.setText("正在停止…")

    @Slot(str)
    def delta(self, text):
        if not self.task or self.task.stop.is_set():
            return
        bar = self.view.verticalScrollBar()
        follow = bar.value() >= bar.maximum() - 20
        cursor = QTextCursor(self.view.document())
        cursor.movePosition(QTextCursor.End)
        cursor.insertText(text)
        if follow:
            bar.setValue(bar.maximum())

    @Slot(object, str)
    def finish(self, turn, error):
        stopped = self.task.stop.is_set()
        self.task = None
        self.busy(False)
        if turn is None or stopped:
            self.render()
            self.note.setText(error or "已停止，未保存本次回答。")
            if not self.retrying:
                self.input.setPlainText(self.question)
        else:
            self.question = ""
            cid = self.db.save_turn(self.scope, self.chat_id, turn, self.retrying)
            draft = self.input.toPlainText()
            self.reload(cid)
            if draft:
                self.input.setPlainText(draft)
        self.input.setFocus()
        self.host.refresh()

    def open_source(self, url):
        if url.scheme() not in ("trace", "source"):
            return
        index, *ids = [int(i) for i in url.path().split("/")]
        turn = self.turns[index]
        if url.scheme() == "trace":
            dlg = QDialog(self)
            dlg.setWindowTitle("检索详情")
            dlg.resize(645, 390)
            layout = QVBoxLayout(dlg)
            info = QPlainTextEdit()
            info.setReadOnly(True)
            rows = [
                "本地检索问题",
                turn.query,
                "",
                *turn.trace,
            ]
            if turn.refs:
                rows.extend(["", "选用资料与片段开头（编号对应回答引用）"])
            for i, ref in enumerate(turn.refs, 1):
                score = ref["cosine"]
                search = "英文补查" if ref.get("english_match") else "原查询"
                details = []
                if ref.get("dense_rank"):
                    details.append(f"语义排名 {ref['dense_rank']}")
                if ref.get("term_count"):
                    matched = ref["matched"]
                    details.append(
                        f"命中词 {len(matched)}/{ref['term_count']}  "
                        + "、".join(matched[:8])
                    )
                if ref.get("added_chars"):
                    details.append(f"补入相邻原文 {ref['added_chars']} 字符")
                extra = "   ·   ".join(details) + "\n" if details else ""
                rows.append(
                    f"[{i}] {ref['source']} · {ref['location']}\n"
                    f"{search}   ·   余弦相似度 {round(score, 3) if score is not None else '—'}"
                    f"   ·   关键词排名 {ref['keyword_rank'] or '—'}\n{extra}{ref['key']}\n"
                )
            info.setPlainText("\n".join(rows))
            layout.addWidget(info)
            layout.addWidget(button("关闭", dlg.accept, "primary"), 0, Qt.AlignRight)
        else:
            ref = turn.refs[ids[0]]
            doc = next(
                (
                    d
                    for d in self.db.documents(self.scope.course)
                    if d.id == ref["document_id"]
                ),
                None,
            )
            with self.db.connect() as db:
                valid = db.execute(
                    "SELECT 1 FROM documents WHERE id=? AND digest=?",
                    (ref["document_id"], ref["digest"]),
                ).fetchone()
            if not doc or not valid:
                QMessageBox.information(
                    self, "引用来源", "这份资料已移除，原引用不再可用。"
                )
                return
            dlg = Preview(self, doc, self.db.sections(doc.id))
            dlg.view.find("【" + ref["location"].split(" 至 ")[0] + "】")
            dlg.view.find(ref["key"].splitlines()[0])
        dlg.exec()
        dlg.deleteLater()
