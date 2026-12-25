import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from forexam.services.importer import Cancelled, ImportBatch
from forexam.storage.library import DDL, Library


def run(db, course, *paths, topic=None):
    return ImportBatch(db, course, topic, paths).run(lambda *_: None)


def test_upgrade_reopen_and_scope(tmp_path):
    with closing(sqlite3.connect(tmp_path / "forexam.sqlite3")) as con:
        con.executescript(DDL + "INSERT INTO courses(name) VALUES('旧课');")
    db = Library(tmp_path)
    cid = db.catalogue()[0][0]
    db.edit_course(cid, "网络", "秋季")
    tid = db.edit_topic(cid, "传输层")
    a, b = tmp_path / "第一份.txt", tmp_path / "同内容.md"
    a.write_text("流量控制", encoding="gb18030")
    b.write_bytes(a.read_bytes())
    results = run(db, cid, a, b, topic=tid)
    assert [r.status for r in results] == ["已导入", "跳过"]
    second = db.create("其他课")
    assert run(db, second, b)[0].status == "已导入"
    doc = db.documents(cid)[0]
    with pytest.raises(ValueError):
        db.move(second, db.documents(second)[0].id, tid)
    a.write_text("外部已修改", encoding="utf8")
    db = Library(tmp_path)
    assert db.catalogue()[-1] == (cid, "网络", "秋季")
    assert db.sections(doc.id) == [("全文", "流量控制")]
    with db.connect() as con:
        assert (
            con.execute(
                "SELECT content FROM originals WHERE document_id=?", (doc.id,)
            ).fetchone()[0]
            == b.read_bytes()
        )
    db.remove_topic(cid, tid)
    assert db.documents(cid)[0].topic_id is None
    new = db.edit_topic(cid, "主题二")
    db.move(cid, doc.id, new)
    assert db.documents(cid)[0].topic_id == new
    db.remove_document(second, doc.id)
    assert db.documents(cid)
    db.remove_course(cid)
    assert db.documents(second) and not db.sections(doc.id)
    assert a.read_text(encoding="utf8") == "外部已修改"
    with db.connect() as con:
        assert con.execute("PRAGMA foreign_key_check").fetchall() == []
        assert con.execute("SELECT count(*) FROM originals").fetchone()[0] == 1
        assert con.execute("PRAGMA user_version").fetchone()[0] == 3


def test_cancel_rolls_back_and_keeps_previous(tmp_path):
    db = Library(tmp_path)
    cid = db.create("课程")
    source = tmp_path / "a.md"
    source.write_text("content")

    def abort():
        raise Cancelled()

    with pytest.raises(Cancelled):
        db.store(cid, None, source, source, "hash", [("1", "123")], abort)
    assert db.documents(cid) == []
    batch = ImportBatch(db, cid, None, [source, source])

    def report(i, *_):
        if i == 1:
            batch.stop.set()

    assert len(batch.run(report)) == 1
    assert len(db.documents(cid)) == 1


def test_office_and_pdf(tmp_path):
    import pymupdf
    from docx import Document
    from pptx import Presentation
    from pptx.util import Inches

    db = Library(tmp_path)
    cid = db.create("课程")
    word, slides, pdf, broken = [
        tmp_path / f for f in ("实验报告.DOCX", "网络.pptx", "提纲.pdf", "空文件.docx")
    ]
    d = Document()
    d.add_heading("第一章", level=1)
    d.add_table(1, 1).cell(0, 0).text = "表格示例"
    d.add_paragraph("小结")
    d.save(word)
    p = Presentation()
    s = p.slides.add_slide(p.slide_layouts[0])
    s.shapes.title.text = "知识点"
    s.notes_slide.notes_text_frame.text = "示例备注"
    s = p.slides.add_slide(p.slide_layouts[6])
    s.shapes.add_table(1, 1, 0, 0, Inches(2), Inches(1)).table.cell(
        0, 0
    ).text = "PPT表格"
    p.save(slides)
    with pymupdf.open() as doc:
        for text in ("第一章", "第二章"):
            doc.new_page().insert_text((30, 45), text, fontname="china-s")
        doc.save(pdf)
    broken.touch()
    results = run(db, cid, word, broken, slides, pdf)
    assert [r.status for r in results] == ["已导入", "失败", "已导入", "已导入"], (
        results
    )
    pdfdoc, deck, report = db.documents(cid)
    assert [s for _, s in db.sections(report.id)] == ["第一章", "表格示例", "小结"]
    assert "示例备注" in db.sections(deck.id)[0][1]
    assert db.sections(deck.id)[1] == ("幻灯片 2", "PPT表格")
    assert db.sections(pdfdoc.id)[1][0] == "第 2 页"
    assert "第二章" in db.sections(pdfdoc.id)[1][1].replace(" ", "")


def test_scan_and_picture(tmp_path):
    import pymupdf
    from PIL import Image, ImageDraw, ImageFont

    font = Path("C:/Windows/Fonts/msyh.ttc")
    if not font.is_file():
        pytest.skip("Requires Microsoft YaHei")
    im = Image.new("RGB", (580, 125), "white")
    ImageDraw.Draw(im).text(
        (30, 20), "课程测试 12345", fill="black", font=ImageFont.truetype(str(font), 55)
    )
    image = tmp_path / "scan.png"
    pdf = tmp_path / "scan.pdf"
    im.save(image)
    with pymupdf.open() as doc:
        page = doc.new_page(width=580, height=125)
        page.insert_image(page.rect, filename=str(image))
        doc.save(pdf)
    db = Library(tmp_path)
    cid = db.create("测试")
    results = run(db, cid, image, pdf)
    assert all(r.status == "已导入" for r in results), results
    for doc in db.documents(cid):
        loc, text = db.sections(doc.id)[0]
        assert "OCR" in loc and "12345" in text
