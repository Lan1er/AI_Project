import logging
from threading import Event

from PySide6.QtCore import QObject, QRunnable, Signal, Slot

from ..graphs.qa import ask
from ..services.cloud import Cancelled, ChatError


class Channel(QObject):
    stage = Signal(str)
    delta = Signal(str)
    done = Signal(object, str)


class ChatTask(QRunnable):
    def __init__(self, db, cfg, scope, question, history):
        super().__init__()
        self.args = (db, cfg, scope, question, history)
        self.stop = Event()
        self.signals = Channel()

    @Slot()
    def run(self):
        try:
            result = ask(
                *self.args, self.stop, self.signals.stage.emit, self.signals.delta.emit
            )
            self.signals.done.emit(result, "")
        except Cancelled:
            self.signals.done.emit(None, "已停止，未保存本次回答。")
        except ChatError as exc:
            self.signals.done.emit(None, str(exc))
        except Exception as exc:  # noqa: BLE001 - Qt boundary, omit request content in logs
            logging.getLogger(__name__).error("Chat failed (%s)", type(exc).__name__)
            self.signals.done.emit(None, "问答失败，请检查索引、模型配置和网络。")
