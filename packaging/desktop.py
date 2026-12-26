import multiprocessing
import os
import sys
import tempfile
import traceback
from pathlib import Path


def check(root):
    from threading import Event

    import pymupdf
    from docx import Document
    from PIL import Image
    from pptx import Presentation
    from PySide6.QtCore import QThreadPool
    from PySide6.QtWidgets import QApplication

    from forexam.graphs.qa import ask
    from forexam.ingestion.readers import read, recognize
    from forexam.retrieval.chunks import tokens
    from forexam.retrieval.index import dense
    from forexam.storage.chats import Scope
    from forexam.storage.config import LOCAL
    from forexam.ui.formulas import formula
    from forexam.ui.window import Window

    app = QApplication([])
    app.setStyle("Fusion")
    w = Window(LOCAL / "settings.json")
    w.show()
    cid = w.library.create("测试")
    w.library.save_set(
        cid,
        "试卷",
        [
            {
                "kind": "简答题",
                "stem": "什么是进程？",
                "options": [],
                "answer": "资源分配的单位",
                "explanation": "",
            }
        ],
    )
    for i in range(9):
        w.navigate(i)
        w.theme()
        app.processEvents()
    QThreadPool.globalInstance().waitForDone()
    app.processEvents()
    doc = Document()
    doc.add_paragraph("Hello")
    doc.save(root / "test.docx")
    slides = Presentation()
    slides.slides.add_slide(slides.slide_layouts[0]).shapes.title.text = "Hello"
    slides.save(root / "test.pptx")
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((72, 72), "Hello")
        pdf.save(root / "test.pdf")
    for ext in ("docx", "pptx", "pdf"):
        assert "Hello" in str(read(root / ("test." + ext), lambda *_: None))
    assert (Path(sys._MEIPASS) / "tika-app-3.4.0.jar").is_file()
    assert formula("x^2", False)
    assert tokens("操作系统进程")
    with dense(root, "test", True) as client:
        assert client.collection_exists("test")
    assert (
        ask(
            w.library,
            w.cfg,
            Scope(None, None, "free"),
            "test",
            [],
            Event(),
            print,
            print,
            client=lambda *_: ("ok", 1),
        ).answer
        == "ok"
    )
    recognize(Image.new("RGB", (360, 100), "white"))
    w.close()
    assert Window(LOCAL / "settings.json").library.sets(cid)[0][3] == 1
    QThreadPool.globalInstance().waitForDone()


def main():
    multiprocessing.freeze_support()
    if sys.argv[1:] == ["--self-test"]:
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["LOCALAPPDATA"] = tmp
            os.environ["QT_QPA_PLATFORM"] = "offscreen"
            try:
                check(Path(tmp))
            except Exception:  # noqa: BLE001 - windowed diagnostics have no stderr
                Path(tempfile.gettempdir(), "forexam-check.log").write_text(
                    traceback.format_exc(), encoding="utf8"
                )
                return 1
        return 0
    from forexam.__main__ import main as launch

    return launch()


if __name__ == "__main__":
    sys.exit(main())
