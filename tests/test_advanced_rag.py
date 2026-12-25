"""Deterministic ranking, context boundaries, evidence policy and trace persistence."""

from dataclasses import replace
from threading import Event

import pytest

from forexam.graphs.qa import ask
from forexam.retrieval.chunks import LIMIT, OVERLAP
from forexam.retrieval.context import MAX_REFS, expand_context
from forexam.retrieval.index import CourseIndex, sql
from forexam.retrieval.ranking import POOL, Hit, rerank
from forexam.services.importer import ImportBatch
from forexam.storage.chats import Scope, Turn
from forexam.storage.config import Settings
from forexam.storage.library import Library
from forexam.ui.transcript import render


def hit(n, text, terms=()):
    return Hit(1, "book", "page", text, 0.65, n, n, n, terms, 2)


def test_diversity_and_numbers():
    text = "The explanation of the time complexity of this algorithm is " * 3
    hits = [
        hit(1, text + "10"),
        hit(2, text + "20"),
        hit(3, "A complementary explanation."),
        hit(4, text.replace(" ", "  ") + "10"),
    ]
    assert [h.pid for h in rerank(hits, [], 6)] == [1, 3, 2]


def test_promote_specific_coverage_beyond_six():
    hits = [hit(i, f"page number {i}", ("page",)) for i in range(1, 8)]
    terms = ["page", "fault"]
    hits.append(hit(8, "page fault definition", tuple(terms)))
    assert rerank(hits, terms, 5)[0].pid == 8


def test_compound_term_beats_scattered_terms():
    terms = ("page", "fault")
    hits = [hit(1, "page lookup, then a fault", terms), hit(2, "Page fault", terms)]
    assert rerank(hits, terms, 1)[0].pid == 2


class Encoder:
    digest = "test"
    calls = 0

    def embed(self, texts):
        self.calls += 1
        return [
            ([0.0, 1.0] if "irrelevant" in text else [1.0, 0.0]) + [0.0] * 1022
            for text in texts
        ]


def test_pool_scoring_and_scope(tmp_path, monkeypatch):
    db = Library(tmp_path)
    course = db.create("Scope")
    topic = db.edit_topic(course, "Selected")
    encoder = Encoder()
    idx = CourseIndex(db, course, lambda: encoder)
    monkeypatch.setattr("forexam.graphs.qa.CourseIndex", lambda *_: idx)
    paths = []
    for n in range(POOL + 1):
        path = tmp_path / f"{n}.txt"
        path.write_text(
            f"The number {n}" if n < POOL else "irrelevant keyword", encoding="utf8"
        )
        paths.append(path)
    ImportBatch(db, course, topic, paths).run(lambda *_: None)
    other = tmp_path / "other.txt"
    other.write_text("keyword secret", encoding="utf8")
    ImportBatch(db, course, None, [other]).run(lambda *_: None)
    assert idx.build() == POOL + 2
    encoder.calls = 0
    hits = idx.search("what is the keyword?", topic, "advanced", limit=2 * POOL)
    assert encoder.calls == 1
    assert len(hits) == POOL + 1 and all(h.filename != other.name for h in hits)
    last = next(h for h in hits if h.keyword_rank)
    assert last.matched == ("keyword",) and last.term_count == 1
    assert last.similarity == pytest.approx(0) and last.dense_rank is None

    scope = Scope(course, topic, "strict")

    def cloud(cfg, messages, emit, stop):
        assert "secret" not in str(messages)
        if cfg.advanced_rag:
            assert "irrelevant" not in str(messages)
        return "test [1]", 10

    def run(advanced):
        return ask(
            db,
            Settings(advanced_rag=advanced),
            scope,
            "keyword",
            [],
            Event(),
            lambda _: None,
            lambda _: None,
            client=cloud,
        )

    answer = run(True)
    assert len(answer.refs) == 5 and answer.grounded and answer.trace[0] == "增强混合"
    assert all(r["cosine"] == 1 for r in answer.refs)
    cid = db.save_turn(scope, None, answer)
    assert Library(tmp_path).transcript(cid) == [answer]
    assert run(False).trace[0] == "基础混合"


def test_context_boundaries_and_overlap(tmp_path):
    db = Library(tmp_path)
    idx = CourseIndex(db, db.create("course"))
    idx.files.live.mkdir(parents=True)
    common = "x" * OVERLAP
    center = common + "CENTER" + common
    with sql(idx.files.live) as con:
        con.execute("CREATE TABLE chunks(id,doc,loc,fingerprint,body)")
        con.executemany(
            "INSERT INTO chunks VALUES (?,?,?,?,?)",
            [
                (1, 7, "p1", "v1", "before" + common),
                (2, 7, "p1", "v1", center),
                (3, 7, "p1", "v1", common + "after"),
            ],
        )

    def run():
        ref = {"chunk_id": 2, "location": "p1", "document_id": 7, "digest": "v1"}
        ctx = {"内容": center}
        expand_context(idx, [ref], [ctx])
        return ctx["内容"], ref.get("added_chars", 0)

    assert run() == ("before" + center + "after", 11)
    with sql(idx.files.live) as con:
        con.execute("UPDATE chunks SET loc='p2' WHERE id=3")
        con.execute("UPDATE chunks SET doc=8 WHERE id=1")
    assert run() == (center, 0)
    with sql(idx.files.live) as con:
        con.execute("UPDATE chunks SET doc=7,loc='p1',fingerprint='v2' WHERE id!=2")
    assert run() == (center, 0)


def test_text_budget_and_duplicate_neighbor(tmp_path):
    idx = CourseIndex(Library(tmp_path), 1)
    idx.files.live.mkdir(parents=True)
    with sql(idx.files.live) as con:
        con.execute("CREATE TABLE chunks(id,doc,loc,fingerprint,body)")
        con.executemany(
            "INSERT INTO chunks VALUES (?,1,'p','v',?)",
            [
                (1, "prior " + "b" * OVERLAP),
                (2, "b" * LIMIT),
                (3, "b" * OVERLAP + "adjacent"),
            ],
        )
    refs = [
        {"chunk_id": n, "location": "p", "document_id": 1, "digest": "v"}
        for n in (2, 3, 5, 6, 7)
    ]
    excerpts = [{"内容": "b" * LIMIT} for _ in refs]
    excerpts[-1]["内容"] = "z" * (LIMIT - 3)
    expand_context(idx, refs, excerpts)
    assert excerpts[0]["内容"] == "or " + "b" * LIMIT
    assert sum(len(x["内容"]) for x in excerpts) == MAX_REFS * LIMIT


def test_legacy_and_empty_trace():
    old = Turn("Q", "A", [])
    assert "检索详情" not in render([old], False)
    absent = replace(old, trace=["增强混合", "通过筛选 0 段"])
    assert "检索详情" in render([absent], False)
