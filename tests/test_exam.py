import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from forexam.services.paper import parse_paper, validate
from forexam.storage.config import Settings, save
from forexam.storage.library import Library


@pytest.fixture
def bank(tmp_path):
    db = Library(tmp_path)
    cid = db.create("操作系统")
    items = [
        validate(q, False)
        for q in parse_paper("""一、单选题
1. Which is correct?
A. one B. two
答案：A
二、简答题
1. Explain why
答案：test
三、判断题
1. True?
答案：正确""")
    ]
    sid = db.save_set(cid, "第一次练习", items)
    return db, cid, sid


def test_submission_and_cleanup(bank):
    db, c, sid = bank
    eid = db.start_exam(c, sid, 20)
    with pytest.raises(ValueError):
        db.start_exam(c, None, 10)
    first, second, last = db.paper(eid)
    assert db.draft(eid, first.qid, "A", True)
    assert db.draft(eid, second.qid, "explanation", False)
    assert not db.activity(c)
    assert db.submit_exam(eid) and not db.submit_exam(eid)
    assert not db.draft(eid, first.qid, "B", False)
    assert [r.score for r in db.paper(eid)] == [10, None, 0]
    assert db.exams(c)[0][-3:] == (3, 2, 10)
    assert len(db.mistakes(c)) == 1
    db.grade_exam(eid, second.qid, 7, "manual")
    db.grade_exam(eid, second.qid, 8, "corrected")
    assert db.exams(c)[0][-3:] == (3, 3, 18)
    assert len(db.activity(c, 7)) == 3 and len(db.mistakes(c)) == 2
    db.remove_items(c, sid, last.qid)
    assert db.exams(c)[0][-3:] == (2, 2, 18)
    db.remove_items(c, sid)
    assert not db.exams(c) and not db.activity(c) and not db.mistakes(c)


def test_resume_and_timeout(bank, tmp_path, monkeypatch):
    db, c, sid = bank
    now = [100000]
    monkeypatch.setattr("forexam.storage.exams.timestamp", lambda: now[0])
    eid = db.start_exam(c, sid, 1)
    q = db.paper(eid)[0]
    db.draft(eid, q.qid, "A", True)
    again = Library(tmp_path)
    assert again.paper(eid)[0].marked
    now[0] += 60
    assert not again.draft(eid, q.qid, "B", False)
    reopened = Library(tmp_path)
    assert reopened.paper(eid)[0].score == 10
    assert reopened.exams(c)[0][4] == now[0]
    assert len(reopened.activity(c)) == 3 and not reopened.activity(c, 7)


def test_course_and_mastery(bank):
    db, c, sid = bank
    other = db.create("other")
    with pytest.raises(ValueError):
        db.start_exam(other, sid, 10)
    eid = db.start_exam(c, None, 5, 2, True)
    assert len(db.paper(eid)) == 2
    qid = db.items(c, sid)[0][0]
    aid = db.record(qid, "B", 0, "")
    assert not db.mistakes(c)[0][7]
    db.mark_mastered(qid, aid, True)
    assert db.mistakes(c)[0][7]
    db.record(qid, "B", 0, "")
    assert not db.mistakes(c)[0][7]
    aid = db.record(qid, "A", 10, "")
    assert db.mistakes(c)[0][7]
    db.mark_mastered(qid, aid, False)
    assert not db.mistakes(c)[0][7]
    assert not db.mistakes(other)
    db.remove_course(c)
    assert not db.exams(c)


def test_exam_ui(bank, tmp_path):
    from PySide6.QtCore import QEvent, QThreadPool
    from PySide6.QtWidgets import QApplication

    from forexam.ui.exam import PaperDialog
    from forexam.ui.study import Study
    from forexam.ui.window import Window

    db, c, sid = bank
    app = QApplication.instance() or QApplication([])
    cfg = tmp_path / "settings.json"
    save(cfg, Settings(directory=str(tmp_path)))
    w = Window(cfg)
    w.show()
    w.navigate(4)
    page = w.scroll.widget().findChild(Study)
    eid = db.start_exam(c, sid, 10)
    dlg = PaperDialog(page, db.exams(c)[0])
    dlg.show()
    dlg.options[1].click()
    dlg.mark.click()
    dlg.sheet.setCurrentRow(1)
    dlg.input.setPlainText("reason")
    dlg.sheet.setCurrentRow(0)
    assert dlg.options[1].isChecked() and dlg.mark.isChecked()
    assert db.paper(eid)[1].response == "reason"
    dlg.finish()
    assert "待批 1" in dlg.summary.text()
    dlg.close()
    w.navigate(5)
    page = w.scroll.widget().findChild(Study)
    assert page.section.list.count() == 2
    page.section.mark.click()
    assert page.section.list.count() == 1
    w.navigate(6)
    page = w.scroll.widget().findChild(Study)
    page.section.period.setCurrentIndex(0)
    app.processEvents()
    assert not w.scroll.horizontalScrollBar().maximum()
    QThreadPool.globalInstance().waitForDone()
    app.processEvents()
    w.close()
    w.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)


def test_upgrade_v4(tmp_path):
    import sqlite3
    from contextlib import closing

    from forexam.storage.chats import CHAT_SCHEMA
    from forexam.storage.documents import UPGRADE
    from forexam.storage.library import DDL
    from forexam.storage.practice import SCHEMA

    with closing(sqlite3.connect(tmp_path / "forexam.sqlite3")) as con, con:
        con.executescript(DDL + UPGRADE + CHAT_SCHEMA + SCHEMA)
        con.execute("INSERT INTO courses(name) VALUES('old')")
        con.execute("INSERT INTO practice_sets(course_id,title) VALUES(1,'old')")
        con.execute(
            "INSERT INTO questions(course_id,set_id,content) VALUES(1,1,?)",
            ('{"kind":"填空题","stem":"旧题"}',),
        )
        con.execute(
            "INSERT INTO attempts(question_id,response,score,feedback) VALUES(1,'old',4,'ok')"
        )
    db = Library(tmp_path)
    assert db.activity(1)[0][3] == 4
    assert db.mistakes(1)[0][1]["stem"] == "旧题"
    with db.connect() as con:
        assert not con.execute("PRAGMA foreign_key_check").fetchall()
