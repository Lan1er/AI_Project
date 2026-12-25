"""Window-owned import task. Page navigation does not interrupt a batch."""

import logging

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal, Slot
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QPlainTextEdit,
    QProgressBar,
    QSizePolicy,
    QVBoxLayout,
)

from ..retrieval.index import CourseIndex, Stopped
from .widgets import button, label, row


class Events(QObject):
    progress = Signal(int, str, str)
    finished = Signal(object)


class Task(QRunnable):
    def __init__(self, batch, auto_index):
        super().__init__()
        self.batch = batch
        self.auto_index = auto_index
        self.note = ""
        self.events = Events()

    @Slot()
    def run(self):
        results = self.batch.run(self.events.progress.emit)
        if (
            self.auto_index
            and not self.batch.stop.is_set()
            and any(r.status == "已导入" for r in results)
        ):
            try:
                idx = CourseIndex(self.batch.library, self.batch.course)
                n = idx.build(
                    progress=lambda msg: self.events.progress.emit(
                        len(results) - 1, "更新索引", msg
                    ),
                    stop=self.batch.stop,
                )
                self.note = f"已更新 {n} 份索引"
            except Stopped:
                self.note = "索引已取消，资料已保存"
            except Exception as exc:
                logging.getLogger(__name__).exception("Post-import indexing failed")
                self.note = f"索引失败，资料已保存。{exc}"
        self.events.finished.emit(results)


class ImportBar(QFrame):
    complete = Signal()

    def __init__(self):
        super().__init__()
        self.task = None
        self.setObjectName("card")
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 7, 20, 10)
        self.text = label("")
        self.text.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.cancel = button("取消", self.stop)
        self.details = button("查看明细", self.show_details)
        self.dismiss = button("收起", self.hide)
        actions = row(self.text, self.cancel, self.details, self.dismiss)
        actions.layout().setStretch(0, 1)
        v.addWidget(actions)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(5)
        v.addWidget(self.bar)
        self.hide()

    def start(self, batch, auto_index=False):
        if self.task:
            raise ValueError("请等待当前批次完成")
        self.total = len(batch.paths)
        self.bar.setRange(0, self.total)
        self.bar.setValue(0)
        self.text.setText("正在准备资料…")
        self.cancel.setEnabled(True)
        self.cancel.show()
        self.details.hide()
        self.dismiss.hide()
        self.bar.show()
        self.show()
        self.task = Task(batch, auto_index)
        self.task.events.progress.connect(self.progress)
        self.task.events.finished.connect(self.finish)
        QThreadPool.globalInstance().start(self.task)

    def stop(self):
        if self.task:
            self.task.batch.stop.set()
            self.cancel.setEnabled(False)
            self.text.setText("正在停止，已导入的文件会保留…")

    @Slot(int, str, str)
    def progress(self, index, name, step):
        if self.task and not self.task.batch.stop.is_set():
            self.bar.setValue(index)
            title = f"{index + 1} / {self.total}     {step}    ·    {name}"
            self.text.setToolTip(title)
            self.text.setText(
                self.text.fontMetrics().elidedText(
                    title, Qt.ElideMiddle, max(380, self.width() - 150)
                )
            )

    @Slot(object)
    def finish(self, results):
        note = self.task.note
        self.task = None
        self.results = results
        self.bar.hide()
        self.cancel.hide()
        self.details.show()
        self.dismiss.show()
        counts = [
            f"{status} {sum(r.status == status for r in results)}"
            for status in ("已导入", "跳过", "失败")
        ]
        if self.total > len(results):
            counts.append(f"已取消 {self.total - len(results)}")
        if note:
            counts.append(note)
        self.text.setText("    ·    ".join(counts))
        self.text.setToolTip(self.text.text())
        self.complete.emit()

    def show_details(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("本次导入明细")
        dlg.resize(640, 410)
        v = QVBoxLayout(dlg)
        info = QPlainTextEdit()
        info.setReadOnly(True)
        info.setPlainText(
            self.text.text()
            + "\n\n"
            + "\n\n".join(f"{r.name}\n{r.status}   {r.detail}" for r in self.results)
        )
        v.addWidget(info)
        v.addWidget(button("关闭", dlg.accept, "primary"), 0, Qt.AlignRight)
        dlg.exec()
        dlg.deleteLater()
