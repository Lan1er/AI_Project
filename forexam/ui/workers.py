import logging

from PySide6.QtCore import QObject, QRunnable, Signal, Slot

from ..services.health import probe


class Signals(QObject):
    done = Signal(bool, str)


class Check(QRunnable):
    def __init__(self):
        super().__init__()
        self.signals = Signals()

    @Slot()
    def run(self):
        try:
            result = probe()
        except Exception:
            logging.getLogger(__name__).exception("Ollama detection failed")
            result = False, "检测失败"
        self.signals.done.emit(*result)
