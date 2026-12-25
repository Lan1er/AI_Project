"""Run one index operation in the background while protecting its course from edits."""

import logging
from threading import Event

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal, Slot
from PySide6.QtWidgets import QDialog, QMessageBox, QProgressBar, QVBoxLayout

from ..retrieval.index import Stopped
from .widgets import button, label


class Signals(QObject):
    progress = Signal(str)
    result = Signal(object, str)


class Work(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.signals = Signals()
        self.stop = Event()

    @Slot()
    def run(self):
        try:
            value = self.fn(self.signals.progress.emit, self.stop)
        except Stopped:
            self.signals.result.emit(None, "")
        except Exception as e:
            logging.getLogger(__name__).exception("Local index task failed")
            self.signals.result.emit(None, str(e) or type(e).__name__)
        else:
            self.signals.result.emit(value, "")


class Progress(QDialog):
    def __init__(self, parent, title, fn, cancel):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(425)
        self.setWindowFlag(Qt.WindowCloseButtonHint, False)
        self.work = Work(fn)
        self.done_value = None
        self.error = ""
        self.can_cancel = cancel
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 24, 24, 24)
        v.setSpacing(16)
        self.status = label("正在准备…")
        v.addWidget(self.status)
        bar = QProgressBar()
        bar.setRange(0, 0)
        bar.setFixedHeight(6)
        v.addWidget(bar)
        self.cancel = button("取消", self.reject, "outline")
        if cancel:
            v.addWidget(self.cancel, 0, Qt.AlignRight)
        self.work.signals.progress.connect(self.report)
        self.work.signals.result.connect(self.finish)

    def reject(self):
        if self.can_cancel:
            self.work.stop.set()
            self.status.setText("正在取消，请等待当前批次完成…")
            self.cancel.setEnabled(False)

    @Slot(str)
    def report(self, msg):
        if not self.work.stop.is_set():
            self.status.setText(msg)

    @Slot(object, str)
    def finish(self, value, error):
        self.done_value = value
        self.error = error
        self.accept()


def run_task(parent, title, fn, cancel=True):
    dialog = Progress(parent, title, fn, cancel)
    QThreadPool.globalInstance().start(dialog.work)
    dialog.exec()
    dialog.deleteLater()
    if dialog.error:
        QMessageBox.warning(parent, title, dialog.error)
    return dialog.done_value
