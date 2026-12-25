import logging
import sys
from logging.handlers import RotatingFileHandler

from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QApplication, QMessageBox

from .storage.config import LOCAL
from .ui.window import Window


def report(kind, value, tb):
    logging.getLogger(__name__).error("Application error", exc_info=(kind, value, tb))
    QMessageBox.warning(
        QApplication.activeWindow(),
        "ForExam",
        str(value) or "操作失败，请查看 .local 目录下的日志",
    )


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    sys.excepthook = report
    LOCAL.mkdir(exist_ok=True)
    lock = QLockFile(str(LOCAL / "instance.lock"))
    if not lock.tryLock(0):
        QMessageBox.information(None, "ForExam", "程序已打开，或无法锁定配置目录。")
        return 1
    logging.basicConfig(
        handlers=[
            RotatingFileHandler(
                LOCAL / "forexam.log", maxBytes=512000, backupCount=2, encoding="utf8"
            )
        ],
        format="%(asctime)s %(levelname)s %(message)s",
    )
    window = Window(LOCAL / "settings.json")
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
