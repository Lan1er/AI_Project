import os
from threading import Event

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from forexam.retrieval.chunks import LIMIT, OVERLAP, chunks
from forexam.retrieval.embedding import DIM
from forexam.retrieval.index import CourseIndex, Stopped
from forexam.services.importer import ImportBatch
from forexam.storage.config import Settings, save
from forexam.storage.library import Library


class Fake:
    digest = "test1"

    def __init__(self):
        self.batches = []

    def embed(self, texts):
        self.batches.append(texts)
        return [
            [float("TCP" in t), float("TCP" not in t)] + [0.0] * (DIM - 2)
            for t in texts
        ]


@pytest.fixture
def course(tmp_path):
    library = Library(tmp_path)
    course = library.create("课")
    topic = library.edit_topic(course, "网络")
    model = Fake()

    def add(name, txt, tid=None):
        path = tmp_path / name
        path.write_text(txt, encoding="utf8")
        result = ImportBatch(library, course, tid, [path]).run(lambda *_: None)
        assert result[0].status == "已导入", result
        return library.documents(course)[0].id

    first = add("a.txt", "TCP 通过三次握手建立连接。", topic)
    return library, course, first, topic, add, model


def test_chunk_sources():
    text = ("第一句很长，下一句很短。" * 117) + "尾部"
    pieces = list(chunks([("第 1 页", text), ("第 2 页", "其他内容")]))
    assert pieces[-1] == ("第 2 页", "其他内容")
    assert all(loc == "第 1 页" and 0 < len(t) <= LIMIT for loc, t in pieces[:-1])
    assert text == pieces[0][1] + "".join(s[OVERLAP:] for _, s in pieces[1:-1])
    assert list(chunks([("正文块 1", "标题"), ("正文块 2", "正文")])) == [
        ("正文块 1 至 正文块 2", "标题\n正文")
    ]


def test_incremental_search_and_clear(course):
    from forexam.retrieval.langchain import CourseRetriever

    db, cid, doc, topic, add, model = course
    idx = CourseIndex(db, cid, lambda: model)
    assert idx.build() == 1 and idx.build() == 0 and len(model.batches) == 1
    other = add("b.md", "唐诗题材丰富")
    assert idx.build() == 1 and model.batches[-1] == ["唐诗题材丰富"]
    idx = CourseIndex(Library(db.path.parent), cid, lambda: model)
    hit = idx.search("TCP 握手")[0]
    assert hit.doc == doc and hit.similarity > 0.99 and hit.keyword_rank == 1
    record = CourseRetriever(index=idx, topic=topic).invoke("TCP")[0]
    assert (
        record.metadata["document_id"] == doc and record.metadata["source"] == "a.txt"
    )
    assert "三次握手" in record.page_content
    assert [h.doc for h in idx.search("TCP", topic=topic)] == [doc]
    assert idx.search("TCP", topic=0, mode="keyword") == []
    db.move(cid, doc, None)
    assert idx.search("TCP", topic=0, mode="keyword")[0].doc == doc
    db.remove_document(cid, other)
    assert idx.summary().counts == {doc: 1}
    assert idx.search("唐诗", mode="keyword") == []
    assert len(idx.search("TCP", mode="dense")) == 1
    summary = idx.summary()
    assert idx.clear(True) == summary.vectors > 0
    assert idx.search("TCP", mode="keyword")[0].doc == doc
    with pytest.raises(ValueError):
        idx.search("TCP")
    assert idx.build() == 1
    assert idx.clear() > 0
    assert idx.summary().counts == {} and db.sections(doc)
    assert idx.build(force=True) == 1
    db.remove_course(cid)
    assert not idx.files.directory.exists()


def test_interrupted_build(course):
    db, cid, doc, _, add, model = course
    idx = CourseIndex(db, cid, lambda: model)
    idx.build()
    add("b.txt", "其他文字")

    def fail(_):
        raise RuntimeError("offline")

    instance = Fake()
    instance.embed = fail
    idx.model = lambda: instance
    with pytest.raises(RuntimeError):
        idx.build()
    assert idx.summary().counts == {doc: 1}
    stop = Event()
    with pytest.raises(Stopped):
        idx.build(True, lambda _: stop.set(), stop)
    assert idx.summary().counts == {doc: 1}
    idx.model = lambda: model
    idx.files.live.rename(idx.files.directory / "previous")
    assert idx.search("TCP")[0].doc == doc
    model.digest = "new"
    assert idx.build() == 2
    foreign = idx.files.live / "unrelated.txt"
    foreign.write_text("keep")
    with pytest.raises(ValueError):
        idx.clear()
    assert foreign.read_text() == "keep"


def test_ui_indexing(course, tmp_path, monkeypatch):
    from PySide6.QtCore import QThreadPool, QTimer, QUrl
    from PySide6.QtWidgets import QApplication, QComboBox, QMessageBox, QPushButton

    from forexam.retrieval import embedding
    from forexam.ui import storage
    from forexam.ui.knowledge import Knowledge
    from forexam.ui.search import Search
    from forexam.ui.window import Window

    db, cid, _, _, _, model = course
    monkeypatch.setattr(embedding, "ensure", lambda: model.digest)
    monkeypatch.setattr(
        embedding.LocalModel, "embed", lambda self, texts: model.embed(texts)
    )
    monkeypatch.setattr(storage, "confirmed", lambda *_: True)
    monkeypatch.setattr(QMessageBox, "information", lambda *_: None)
    app = QApplication.instance() or QApplication([])
    cfg = tmp_path / "settings.json"
    save(cfg, Settings(directory=str(tmp_path)))
    w = Window(cfg)
    w.show()
    w.open_course(cid)
    ui = w.scroll.widget().findChild(Knowledge)
    ui.update_btn.click()
    assert ui.state.ready and ui.lookup_btn.isEnabled()
    ui.auto.setChecked(True)
    path = tmp_path / "extra.txt"
    path.write_text("线性代数", encoding="utf8")
    ui.start([path])
    assert QThreadPool.globalInstance().waitForDone(20000)
    app.processEvents()
    assert len(ui.state.counts) == 2
    dlg = Search(w, db, cid, None, "网络", True)
    assert dlg.mode.currentData() == "advanced" and dlg.limit.currentData() == 6
    dlg.limit.setCurrentIndex(dlg.limit.findData(12))
    dlg.query.setText("TCP")
    dlg.search()
    assert "三次握手" in dlg.results.toPlainText()
    assert (
        "语义排名" in dlg.results.toPlainText()
        and "命中词" in dlg.results.toPlainText()
    )
    selected = []

    def close_preview():
        preview = app.activeModalWidget()
        selected.append(preview.view.textCursor().selectedText())
        preview.accept()

    QTimer.singleShot(50, close_preview)
    dlg.open_hit(QUrl("hit:0"))
    assert "三次握手" in selected[0]
    dlg.mode.setCurrentIndex(dlg.mode.findData("hybrid"))
    dlg.search()
    assert "基础混合" in dlg.footer.text() and "三次握手" in dlg.results.toPlainText()
    dlg.close()
    db.edit_course(cid, "网络", "春季")
    other = db.create("数据结构")
    db.edit_course(other, "数据结构", "秋季")
    ImportBatch(db, other, None, [path]).run(lambda *_: None)
    other_index = CourseIndex(db, other)
    other_index.build()
    w.navigate(7)
    scope = w.scroll.widget().findChild(QComboBox)
    scope.setCurrentIndex(scope.findData("春季"))
    assert scope.currentData() == "春季"
    for btn in w.scroll.widget().findChildren(QPushButton, "danger"):
        btn.click()
    assert (
        not CourseIndex(db, cid).files.directory.exists()
        and len(db.documents(cid)) == 2
    )
    assert (
        other_index.search("线性代数", mode="keyword")[0].doc
        == db.documents(other)[0].id
    )
    w.close()
