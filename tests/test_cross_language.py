from dataclasses import replace
from threading import Event
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document

from forexam.graphs.qa import ask
from forexam.retrieval.index import CourseIndex
from forexam.services.cloud import Cancelled, ChatError
from forexam.services.importer import ImportBatch
from forexam.storage.chats import Scope, Turn
from forexam.storage.config import Settings
from forexam.storage.library import Library


@pytest.fixture
def qa(tmp_path, monkeypatch):
    db = Library(tmp_path)
    course = db.create("系统")
    topic = db.edit_topic(course, "同步")
    for scope, name in [(topic, "book"), (None, "other")]:
        path = tmp_path / f"{name}.txt"
        path.write_text(name, encoding="utf8")
        ImportBatch(db, course, scope, [path]).run(lambda *_: None)
    doc, other = sorted(d.id for d in db.documents(course))
    monkeypatch.setattr(
        CourseIndex,
        "summary",
        lambda _: SimpleNamespace(counts={doc: 1, other: 1}, ready=True),
    )

    def hit(text, score, id_=doc):
        return Document(
            page_content=text,
            metadata={
                "document_id": id_,
                "location": "slide 1",
                "cosine": score,
                "keyword_rank": None,
                "source": "book.txt",
            },
        )

    english = hit("A semaphore is a counter for synchronization.", 0.61)
    original = hit("Processes send signals.", 0.47)
    state = SimpleNamespace(
        question="什么是信号量",
        cfg=Settings(),
        stop=Event(),
        calls=[],
        queries=[],
        emitted=[],
        translation="semaphore",
        answer="用于同步 [1]",
        results={
            "semaphore": [hit("out of scope", 0.9, other), english, english],
            "What is a semaphore?": [english],
        },
        initial=[original],
        hit=hit,
    )

    def search(query):
        state.queries.append(query)
        return state.results.get(query, state.initial)

    def model(cfg, messages, emit, stop, **kw):
        state.calls.append(messages)
        if kw:
            assert kw == {"max_tokens": 96}
            if isinstance(state.translation, Exception):
                raise state.translation
            emit(state.translation)
            return state.translation, 25
        emit(state.answer)
        return state.answer, 100

    def run():
        return ask(
            db,
            state.cfg,
            Scope(course, topic, "strict"),
            state.question,
            [Turn("旧问题", "旧答案", [], model="test")],
            state.stop,
            lambda _: None,
            state.emitted.append,
            client=model,
            retriever=SimpleNamespace(invoke=search),
        )

    state.run = run
    return state


def test_cross_language(qa):
    turn = qa.run()
    assert qa.queries == [qa.question, "semaphore"]
    rewrite, answer = qa.calls
    assert len(rewrite) == 2 and rewrite[-1]["content"] == qa.question
    assert "旧问题" not in str(rewrite) and "Processes" not in str(rewrite)
    assert "semaphore" in answer[-1]["content"] and answer[-1]["content"].endswith(
        qa.question
    )
    assert "out of scope" not in str(answer)
    assert qa.emitted == [qa.answer]
    assert len(turn.refs) == 2 and "semaphore" in turn.refs[0]["key"]
    assert turn.refs[0]["english_match"] and not turn.refs[1].get("english_match")
    assert "Processes" in turn.refs[1]["key"]
    assert "semaphore" in turn.query and turn.grounded and turn.tokens == 125


def test_high_scores_do_not_guarantee_cross_language_match(qa):
    qa.initial = [
        qa.hit("Operating system overview", 0.58),
        qa.hit("System calls", 0.57),
    ]
    qa.answer = "没有这个来源 [4]"
    turn = qa.run()
    assert "semaphore" in turn.refs[0]["key"]
    assert not turn.grounded and "缺少有效引用" in turn.answer


@pytest.mark.parametrize("case", ["english", "chinese", "disabled"])
def test_single_request(qa, case):
    if case == "english":
        qa.question = "What is a semaphore?"
    elif case == "chinese":
        qa.initial = [
            qa.hit("信号量 semaphore 可以控制多个进程对共享资源的访问。", 0.5)
        ]
    else:
        qa.cfg = replace(qa.cfg, english_search=False)
    assert qa.run().grounded
    assert len(qa.calls) == 1 and qa.queries == [qa.question]


def test_local_retry_before_cloud(qa):
    qa.initial = [qa.hit("Not enough evidence", 0.38)]
    assert not qa.run().grounded
    assert qa.queries == [qa.question, "信号量"] and not qa.calls
    qa.results["信号量"] = [qa.hit("An English slide about signals", 0.52)]
    assert qa.run().grounded and qa.queries[-1] == "semaphore"


@pytest.mark.parametrize("bad", ["中文", "line one\nline two", ChatError("failed")])
def test_keep_original(qa, bad):
    qa.translation = bad
    turn = qa.run()
    assert qa.queries == [qa.question] and turn.grounded
    assert len(turn.refs) == 1 and "Processes" in turn.refs[0]["key"]
    assert "原检索结果" in turn.notice


def test_stop_during_translation(qa):
    qa.translation = Cancelled()
    with pytest.raises(Cancelled):
        qa.run()
    assert len(qa.calls) == 1 and not qa.emitted
