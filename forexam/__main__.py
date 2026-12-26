import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PySide6.QtCore import QLockFile, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox, QSplashScreen

from .storage.config import LOCAL, load, save
from .ui.art import logo, svg
from .ui.window import Window


def report(kind, value, tb):
    logging.getLogger(__name__).error("Application error", exc_info=(kind, value, tb))
    QMessageBox.warning(
        QApplication.activeWindow(),
        "ForExam",
        str(value) or "操作失败，请查看 .local 目录下的日志",
    )


def previous_settings():
    override = os.getenv("FOREXAM_PREVIOUS_SETTINGS")
    if override:
        return Path(override).expanduser()
    folder = Path(sys.executable).resolve().parent
    if folder.parent.name.lower() == "dist":
        return folder.parent.parent / ".local" / "settings.json"
    return None


def offer_existing(settings, previous=None):
    if previous is None:
        previous = previous_settings()
    if settings.exists() or previous is None or not previous.is_file():
        return
    try:
        old = load(previous)
    except (ValueError, TypeError, OSError):
        logging.getLogger(__name__).exception("Cannot load previous configuration")
        return
    if not (Path(old.directory) / "forexam.sqlite3").is_file():
        return
    answer = QMessageBox.question(
        None,
        "ForExam · 原有资料库",
        f"沿用原有设置并直接打开以下资料库吗？\n{old.directory}\n\n"
        f"云端接口：{old.endpoint}\n请确认地址可信，并先关闭旧版。\n"
        "选择“否”将创建独立资料库。原文件会保留。",
        QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel,
    )
    if answer == QMessageBox.Cancel:
        return False
    save(settings, old if answer == QMessageBox.Yes else load(settings))
    return True


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setWindowIcon(QIcon(logo()))
    sys.excepthook = report
    LOCAL.mkdir(exist_ok=True, parents=True)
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
    settings = LOCAL / "settings.json"
    splash = None
    if getattr(sys, "frozen", False):
        if offer_existing(settings) is False:
            return 0
        splash = QSplashScreen(
            svg(
                '<rect width="420" height="188" fill="#584bd2"/>'
                '<path fill="white" d="M42 48L64 56V98L42 90ZM69 56L91 48V64L69 73ZM69 79L86 72V88L69 98Z"/>'
                '<text x="110" y="89" font-family="Segoe UI" font-size="47" font-weight="bold" fill="white">ForExam</text>',
                420,
                188,
            )
        )
        splash.showMessage(
            "正在打开学习工作台…\n", Qt.AlignHCenter | Qt.AlignBottom, Qt.white
        )
        splash.show()
        app.processEvents()
    window = Window(settings)
    window.show()
    if splash:
        splash.finish(window)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
