import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication, QCheckBox, QMenu, QPushButton

from forexam.storage.config import Settings, save
from forexam.ui.chat import Chat
from forexam.ui.practice import Practice
from forexam.ui.study import Study
from forexam.ui.window import Window


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(Window, "refresh", lambda self: None)
    path = tmp_path / "test.json"
    save(path, Settings(directory=str(tmp_path)))
    w = Window(path)
    w.resize(966, 695)
    w.show()
    try:
        yield w
    finally:
        w.close()
        w.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)


def test_theme_and_active_tab_keep_drafts(workspace):
    w = workspace
    w.library.create("数学")
    w.navigate(3)
    page = w.scroll.widget().findChild(Practice)
    page.title.setText("考试")
    page.focus.setText("积分")
    page.extra.setText("附步骤")
    page.difficulty.setCurrentIndex(2)
    page.solver.input.setPlainText("草稿")
    page.tabs.setCurrentIndex(2)
    w.nav[3].click()
    w.theme_button.click()
    assert w.scroll.widget().findChild(Practice) is page
    assert (page.title.text(), page.focus.text(), page.extra.text()) == (
        "考试",
        "积分",
        "附步骤",
    )
    assert page.tabs.currentIndex() == page.difficulty.currentIndex() == 2
    assert page.solver.input.toPlainText() == "草稿"
    w.navigate(8)
    toggle = w.scroll.widget().findChild(QCheckBox)
    toggle.click()
    expected = toggle.isChecked()
    w.theme()
    assert w.scroll.widget().findChild(QCheckBox).isChecked() == expected


def test_bank_and_scope(workspace):
    w = workspace
    cid = w.library.create("操作系统")
    tid = w.library.edit_topic(cid, "进程")
    w.library.create("数学")
    w.navigate(3)
    page = w.scroll.widget().findChild(Practice)
    page.course.setCurrentIndex(page.course.findData(cid))
    page.topic.setCurrentIndex(page.topic.findData(tid))
    w.navigate(4)
    exam = w.scroll.widget().findChild(Study)
    assert exam.cid == cid and not exam.section.start.isEnabled()
    next(b for b in exam.findChildren(QPushButton) if b.text() == "前往题库").click()
    page = w.scroll.widget().findChild(Practice)
    assert page.tabs.currentIndex() == 1 and page.topic.currentData() == tid
    page.empty_bank.click()
    assert page.tabs.currentIndex() == 0
    menu = next(
        b.menu() for b in page.findChildren(QPushButton) if "添加题型" in b.text()
    )
    assert isinstance(menu, QMenu)
    menu.actions()[0].trigger()
    assert page.pattern.toPlainText().startswith("单选题 4")
    page.pattern.setPlainText("简答题 101")
    assert not page.generate_button.isEnabled()
    page.pattern.setPlainText("自定义题 2")
    assert page.generate_button.isEnabled()


def test_chat_prompt_only_edits_draft(workspace):
    w = workspace
    w.library.create("计算机网络")
    w.navigate(2)
    chat = w.scroll.widget().findChild(Chat)
    chat.input.setPlainText("TCP")
    chat.prompts.findChild(QPushButton).click()
    w.theme()
    assert chat.input.toPlainText().endswith("：TCP")
    assert not chat.task and not chat.turns
