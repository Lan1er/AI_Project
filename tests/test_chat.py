import json
import os
from dataclasses import replace
from threading import Event

import httpx
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from forexam.graphs.qa import ask
from forexam.retrieval.index import CourseIndex
from forexam.services.cloud import Cancelled, ChatError, complete
from forexam.services.importer import ImportBatch
from forexam.storage.chats import Scope, Turn
from forexam.storage.config import Settings, load, save
from forexam.storage.library import Library


def test_migrate_model(tmp_path):
    p = tmp_path / "test.json"
    save(
        p,
        Settings(
            endpoint="https://api.deepseek.com",
            key_name="DEEPSEEK_API_KEY",
            model="deepseek-chat",
        ),
    )
    assert load(p).model == "deepseek-flash"
    save(p, Settings(endpoint="https://example.com", model="deepseek-chat"))
    assert load(p).model == "deepseek-chat"


def test_memory(tmp_path):
    db = Library(tmp_path)
    course = db.create("网络")
    topic = db.edit_topic(course, "TCP")
    scope = Scope(course, topic, "strict")
    turn = Turn("问题", "回答", [], model="example")
    cid = db.save_turn(scope, None, turn)
    assert Library(tmp_path).transcript(cid) == [turn]
    assert not db.chats(Scope(course, None, "strict"))
    assert not db.chats(Scope(course, topic, "prefer"))
    other = Scope(None, None, "free")
    with pytest.raises(ValueError):
        db.save_turn(other, cid, turn)
    changed = replace(turn, answer="回答2")
    db.save_turn(scope, cid, changed, True)
    assert db.transcript(cid) == [changed]
    db.remove_topic(course, topic)
    assert db.chats(Scope(course, 0, "strict")) == [(cid, "问题")]
    free = db.save_turn(other, None, turn)
    db.remove_course(course)
    assert not db.transcript(cid) and db.transcript(free)
    db.delete_chat(free)
    assert not db.transcript(free)


def test_sse(monkeypatch):
    key = "test-key-only"
    monkeypatch.setenv("DEEPSEEK_API_KEY", key)
    cfg = Settings(
        endpoint="https://api.deepseek.com",
        key_name="DEEPSEEK_API_KEY",
        model="deepseek-flash",
    )
    parts = []

    def ok(req):
        assert req.url.host == "api.deepseek.com"
        assert req.headers["Authorization"] == "Bearer " + key
        assert json.loads(req.content)["stream"]
        data = [{"choices": [{"delta": {"content": s}}]} for s in ("三次", "握手")]
        data.append({"usage": {"total_tokens": 14}, "choices": []})
        return httpx.Response(
            200,
            text=": keepalive\n\n"
            + "".join("data: " + json.dumps(x) + "\n\n" for x in data)
            + "data: [DONE]\n\n",
        )

    assert complete(cfg, [], parts.append, Event(), httpx.MockTransport(ok)) == (
        "三次握手",
        14,
    )
    assert parts == ["三次", "握手"]
    for response in (
        httpx.Response(401, text=key),
        httpx.Response(
            200, text='data: {"choices":[{"delta":{"content":"partial"}}]}\n\n'
        ),
    ):
        with pytest.raises(ChatError) as err:
            complete(
                cfg,
                [],
                parts.append,
                Event(),
                httpx.MockTransport(lambda _, r=response: r),
            )
        assert key not in str(err.value)
    with pytest.raises(ChatError):
        complete(
            replace(cfg, endpoint="https://example.org"),
            [],
            parts.append,
            Event(),
            httpx.MockTransport(ok),
        )
    stop = Event()
    with pytest.raises(Cancelled):
        complete(cfg, [], lambda _: stop.set(), stop, httpx.MockTransport(ok))


def test_gemini(monkeypatch):
    cfg = Settings()
    monkeypatch.setenv("FOREXAM_GEMINI_KEY", "mock-test-token")

    def ok(req):
        assert (
            str(req.url)
            == "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
        )
        assert req.headers["Authorization"] == "Bearer mock-test-token"
        body = json.loads(req.content)
        assert (
            body["model"] == "gemini-3.1-flash-lite"
            and body["reasoning_effort"] == "minimal"
        )
        assert "thinking" not in body
        return httpx.Response(
            200,
            text='data: {"choices":[{"delta":{"content":"OK"},"finish_reason":"stop"}]}\n\n',
        )

    transport = httpx.MockTransport(ok)
    assert complete(cfg, [], lambda _: None, Event(), transport) == ("OK", None)
    with pytest.raises(ChatError, match="Google"):
        complete(
            replace(cfg, endpoint="https://example.com"),
            [],
            lambda _: None,
            Event(),
            transport,
        )


def test_graph(tmp_path, monkeypatch):
    db = Library(tmp_path)
    cid = db.create("测试课程")
    cfg = Settings()
    strict = Scope(cid, None, "strict")
    calls = []

    def cloud(_cfg, messages, emit, _stop):
        calls.append(messages)
        emit("结果")
        return "三次握手 [1]", 170

    def run(scope, history=None, client=cloud, q="TCP 握手"):
        return ask(
            db,
            cfg,
            scope,
            q,
            history or [],
            Event(),
            lambda *_: None,
            lambda *_: None,
            client=client,
        )

    assert "更新索引" in run(strict).answer and not calls
    assert run(Scope(cid, None, "prefer")).notice.startswith("模型补充")
    assert "课程摘录（JSON" not in calls[-1][-1]["content"]

    class Encoder:
        digest = "localtest"

        def embed(self, items):
            return [[1.0] + [0.0] * 1023 for _ in items]

    topic = db.edit_topic(cid, "网络")
    path = tmp_path / "secret_filename.md"
    path.write_text("TCP 通过三次握手建立连接", encoding="utf8")
    ImportBatch(db, cid, topic, [path]).run(lambda *_: None)
    idx = CourseIndex(db, cid, Encoder)
    idx.build()
    idx.clear(True)
    turn = run(strict)
    assert turn.grounded and turn.refs[0]["source"] == path.name
    assert path.name not in str(calls[-1]) and str(tmp_path) not in str(calls[-1])
    assert "TCP 通过三次握手" in calls[-1][-1]["content"]
    follow = run(strict, [turn], q="为什么要这样做？")
    assert "TCP" in follow.query and "三次握手" in calls[-1][2]["content"]
    assert not run(strict, client=lambda *_: ("猜测 [99]", 3)).grounded
    n = len(calls)
    assert not run(strict, q="树莓派").grounded and len(calls) == n
    assert not run(Scope(cid, 0, "strict")).grounded and len(calls) == n
    free = run(Scope(None, None, "free"), client=lambda *_: ("array[0]", 3))
    assert free.answer == "array[0]" and not free.refs


def test_desktop_chat(tmp_path, monkeypatch):
    from PySide6.QtCore import Qt, QThreadPool
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from forexam.ui import chat_worker
    from forexam.ui.chat import Chat
    from forexam.ui.window import Window

    app = QApplication.instance() or QApplication([])
    p = tmp_path / "config.json"
    save(p, Settings(directory=str(tmp_path)))
    w = Window(p)
    w.show()
    w.navigate(2)
    view = w.scroll.widget().findChild(Chat)
    view.mode.setCurrentIndex(view.mode.findData("free"))

    def fake(db, cfg, scope, q, hist, stop, status, emit):
        emit("完整回答")
        return Turn(q, "**完整回答**", [], model="test")

    monkeypatch.setattr(chat_worker, "ask", fake)

    def settle():
        assert QThreadPool.globalInstance().waitForDone(12000)
        app.processEvents()
        assert not w.chat_running

    view.input.setPlainText("我的问题")
    QTest.keyClick(view.input, Qt.Key_Return)
    settle()
    assert "完整回答" in view.view.toPlainText() and len(view.turns) == 1
    view.again.click()
    settle()
    assert len(view.turns) == 1
    view.input.setPlainText("取消这个问题")
    view.go.click()
    view.go.click()
    settle()
    assert len(view.turns) == 1 and view.input.toPlainText() == "取消这个问题"
    view.new.click()
    assert not view.turns
    view.history.setCurrentIndex(0)
    assert len(view.turns) == 1
    view.input.setPlainText("草稿")
    w.theme()
    fresh = w.scroll.widget().findChild(Chat)
    assert fresh.input.toPlainText() == "草稿"
    assert QThreadPool.globalInstance().waitForDone(12000)
    app.processEvents()
    w.close()


def test_chat_source_and_formula(tmp_path):
    from PySide6.QtCore import QThreadPool, QTimer, QUrl
    from PySide6.QtWidgets import QApplication

    from forexam.ui.chat import Chat
    from forexam.ui.transcript import render
    from forexam.ui.window import Window

    app = QApplication.instance() or QApplication([])
    p = tmp_path / "settings.json"
    save(p, Settings(directory=str(tmp_path)))
    w = Window(p)
    cid = w.library.create("通信原理")
    path = tmp_path / "课堂笔记.txt"
    text = "发送时延为比特数除以发送速率。"
    path.write_text(text, encoding="utf8")
    ImportBatch(w.library, cid, None, [path]).run(lambda *_: None)
    doc = w.library.documents(cid)[0]
    refs = [
        {
            "source": doc.name,
            "document_id": doc.id,
            "location": "全文",
            "key": text,
            "cosine": 0.8,
            "keyword_rank": 1,
            "digest": CourseIndex(w.library, cid).sources()[doc.id],
        }
    ]
    turn = Turn("发送时延", r"公式 $t=\frac{L}{R}$ [1] <img src=x>", refs, model="test")
    html = render([turn], False)
    assert (
        "data:image/png;base64," in html
        and "<img src=x>" not in html
        and "source:0/0" in html
    )
    w.library.save_turn(Scope(cid, None, "strict"), None, turn)
    w.navigate(2)
    chat = w.scroll.widget().findChild(Chat)
    captured = []

    def verify():
        dlg = app.activeModalWidget()
        captured.append(dlg.view.textCursor().selectedText())
        dlg.accept()

    QTimer.singleShot(30, verify)
    chat.open_source(QUrl("source:0/0"))
    assert captured == [text]
    QThreadPool.globalInstance().waitForDone()
    w.close()


def test_v2_upgrade(tmp_path):
    import sqlite3
    from contextlib import closing

    from forexam.storage.library import DDL, UPGRADE

    with closing(sqlite3.connect(tmp_path / "forexam.sqlite3")) as con:
        con.executescript(
            DDL + UPGRADE + "INSERT INTO courses(name) VALUES('保留课程');"
        )
    db = Library(tmp_path)
    cid = db.catalogue()[0][0]
    assert db.catalogue()[0][1] == "保留课程"
    scope = Scope(cid, None, "strict")
    db.save_turn(scope, None, Turn("问题", "答案", []))
    assert len(Library(tmp_path).chats(scope)) == 1
