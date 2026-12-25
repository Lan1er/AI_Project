import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QMimeData, QPointF, Qt, QThreadPool, QTimer, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import QApplication, QPushButton

from forexam.storage.config import Settings, save
from forexam.ui.knowledge import Knowledge
from forexam.ui.window import Window


def test_navigation_import_and_preview(tmp_path):
    app = QApplication.instance() or QApplication([])
    cfg = tmp_path / "settings.json"
    save(cfg, Settings(directory=str(tmp_path)))
    w = Window(cfg)
    w.show()
    other = w.library.create("数学")
    cid = w.library.create("网络")
    topic = w.library.edit_topic(cid, "主题")
    w.open_course(cid)
    page = w.scroll.widget().findChild(Knowledge)
    page.course_picker.setCurrentIndex(page.course_picker.findData(other))
    assert w.course_id == other
    w.open_course(cid)
    page = w.scroll.widget().findChild(Knowledge)
    page.topic_picker.setCurrentIndex(page.topic_picker.findData(topic))
    src = tmp_path / "导入测试.txt"
    src.write_text("TCP 实验\nTCP 协议", encoding="utf8")
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(src))])
    drop = QDropEvent(QPointF(5, 5), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier)
    page.zone.dropEvent(drop)
    assert drop.isAccepted()
    w.navigate(7)
    assert QThreadPool.globalInstance().waitForDone(12000)
    app.processEvents()
    assert w.imports.task is None
    w.navigate(1)
    page = w.scroll.widget().findChild(Knowledge)
    assert page.table.rowCount() == 1 and page.visible_docs[0].topic_id == topic
    page.search.setText("missing")
    assert not page.visible_docs
    page.search.clear()
    seen = []

    def preview():
        dlg = app.activeModalWidget()
        try:
            dlg.find.setText("TCP")
            seen.append(dlg.view.textCursor().selectedText())
            line = dlg.position.text()
            dlg.jump(1)
            seen.append(line != dlg.position.text())
        finally:
            dlg.accept()

    QTimer.singleShot(50, preview)
    page.table.cellWidget(0, 4).findChild(QPushButton).click()
    assert seen == ["TCP", True]
    w.close()
