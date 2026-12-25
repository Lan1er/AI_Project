import json
import os
from threading import Event

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from forexam.graphs.practice import generate, grade, local_score
from forexam.retrieval.index import Stopped
from forexam.services.paper import parse_paper, plan, validate
from forexam.storage.config import Settings, save
from forexam.storage.library import Library

PAPER = """一、单项选择题（共1题）
1. 选一项
A. 甲 B. 乙
答案：B
二、多选题
1、选择两项
A. a B. b C. c
答案：AC
三、判断题
1. 判断
答案：对
四、计算题
1. 计算 1+2"""


def questions():
    return [validate(q, False) for q in parse_paper(PAPER)]


def test_paper():
    qs = questions()
    assert [q["kind"] for q in qs] == plan("单选题 1\n多选题 1\n判断题 1\n计算题 1")
    assert local_score(qs[0], "B")[0] == 10
    assert local_score(qs[1], "CA")[0] == 10
    assert local_score(qs[1], "A")[0] == 0
    assert local_score(qs[2], "A")[0] == 10
    assert local_score(qs[3], "3") is None
    for bad in ["待确认 1", "单选题 0", "多选题 101"]:
        with pytest.raises(ValueError):
            plan(bad)
    with pytest.raises(ValueError):
        validate({**qs[1], "answer": "A"}, False)


def test_delete_and_reopen(tmp_path):
    db = Library(tmp_path)
    a, b = db.create("a"), db.create("b")
    sid = db.save_set(a, "test", questions())
    other = db.save_set(b, "test", questions())
    db = Library(tmp_path)
    items = db.items(a, sid)
    assert len(items) == 4
    for i, _ in items:
        db.record(i, "A", 0, "错")
    db.remove_items(b, sid, items[0][0])
    assert len(db.items(a, sid)) == 4
    db.remove_items(a, sid, items[0][0])
    assert len(db.attempts(a)) == len(db.items(a, sid)) == 3
    db.remove_items(a, sid)
    assert not db.sets(a) and not db.attempts(a)
    db.save_set(a, "more", questions())
    db.remove_items(a)
    assert not db.sets(a) and len(db.items(b, other)) == 4
    db.remove_course(b)
    assert not db.items(b, other)


def test_generation(monkeypatch):
    import forexam.graphs.practice as flow

    monkeypatch.setattr(
        flow, "materials", lambda *_: [("secret", "page", "unit", 1, "digest")]
    )
    kinds = plan("单选题 2\n判断题 3")
    calls = []

    def fake(cfg, msg, emit, stop, **kw):
        assert "secret" not in str(msg)
        types = json.loads(msg[1]["content"])["题型"]
        calls.extend(types)
        return json.dumps(
            [
                {
                    "kind": k,
                    "stem": f"{len(calls)}-{i}",
                    "options": ["a", "b"],
                    "answer": "A",
                    "explanation": "ok",
                    "source": 1,
                }
                for i, k in enumerate(types)
            ]
        ), 0

    def run(client, stop=None):
        stop = stop or Event()
        return generate(
            None, None, 1, None, None, kinds, "", "", True, lambda _: None, stop, client
        )

    result = run(fake)
    assert calls == kinds == [q["kind"] for q in result]
    assert all(q["excerpt"] == "unit" for q in result)
    for key, value in [
        ("source", 0),
        ("kind", "填空题"),
        ("source", 2),
        ("stem", "repeat"),
    ]:

        def bad(*args, field=key, v=value, **kw):
            items = json.loads(fake(*args, **kw)[0])
            for item in items:
                item[field] = v
            return json.dumps(items), 0

        with pytest.raises(ValueError):
            run(bad)
    stop = Event()
    stop.set()
    with pytest.raises(Stopped):
        run(fake, stop)


def test_grade():
    result = {
        "criteria": [
            {"point": "公式", "max": 4, "earned": 4},
            {"point": "计算", "max": 6, "earned": 1},
        ],
        "feedback": "核对",
    }

    def fake(*args, **kw):
        return json.dumps(result), 0

    assert grade(None, {}, "response", Event(), fake)[0] == 5
    result["criteria"][0]["max"] = 5
    with pytest.raises(ValueError):
        grade(None, {}, "response", Event(), fake)


def test_scoped_content_and_clear(tmp_path):
    from forexam.graphs.practice import materials
    from forexam.retrieval.index import CourseIndex
    from forexam.services.importer import ImportBatch

    class Encoder:
        digest = "fake"

        def embed(self, texts):
            return [[1.0] + [0.0] * 1023 for _ in texts]

    db = Library(tmp_path)
    course = db.create("范围")
    topic = db.edit_topic(course, "主题")
    for n in (1, 2):
        p = tmp_path / f"{n}.txt"
        p.write_text(f"chapter {n}", encoding="utf8")
        ImportBatch(db, course, topic, [p]).run(lambda *_: None)
    idx = CourseIndex(db, course, Encoder)
    idx.build()
    doc = db.documents(course)[0]
    rows = materials(db, course, topic, doc.id, "", 6, Event())
    assert len(rows) == 1 and rows[0][0] == doc.name
    assert rows[0][-1] == idx.sources()[doc.id]
    assert [
        h.doc for h in idx.search("chapter", topic, "advanced", document=doc.id)
    ] == [doc.id]
    db.save_set(course, "练习", questions())
    idx.clear()
    assert db.sets(course)
    db.clear_practice([course])
    assert not db.sets(course) and len(db.documents(course)) == 2


def test_practice_ui(tmp_path, monkeypatch):
    from PySide6.QtCore import QThreadPool
    from PySide6.QtWidgets import QApplication

    from forexam.ui.practice import Paper, Practice, Quiz
    from forexam.ui.window import Window

    app = QApplication.instance() or QApplication([])
    p = tmp_path / "settings.json"
    save(p, Settings(directory=str(tmp_path)))
    w = Window(p)
    w.library.create("测试")
    w.navigate(3)
    page = w.scroll.widget().findChild(Practice)
    dialog = Paper(page, parse_paper(PAPER), PAPER)
    dialog.finish(True)
    page.save("题组", dialog.items)
    assert page.list.count() == 4
    page.reuse()
    assert plan(page.pattern.toPlainText()) == [q["kind"] for q in questions()]
    q = Quiz(page, page.items)
    q.options[1].click()
    q.submit()
    assert q.scores[q.qid][1] == 10
    q.move(1)
    q.move(-1)
    assert q.options[1].isChecked()
    q.close()
    monkeypatch.setattr("forexam.ui.practice.confirmed", lambda *_: True)
    page.list.setCurrentRow(0)
    page.delete("one")
    assert page.list.count() == 3 and not page.logs
    QThreadPool.globalInstance().waitForDone()
    app.processEvents()
    w.close()
