import os
from dataclasses import replace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QThreadPool, QTimer
from PySide6.QtWidgets import QApplication, QCheckBox, QLineEdit, QPushButton

from forexam.services.health import probe
from forexam.storage.config import Settings, load, save
from forexam.storage.library import Library
from forexam.ui.window import Window


def test_database(tmp_path):
    db = Library(tmp_path)
    db.create("  操作系统  ")
    for name in ["操作系统", " ", "A" * 61]:
        with pytest.raises(ValueError):
            db.create(name)
    assert Library(tmp_path).courses()[0][0] == "操作系统"


def test_no_secret(tmp_path, monkeypatch):
    path = tmp_path / "cfg.json"
    monkeypatch.setenv("TEST_API_KEY", "secret-test-token")
    cfg = Settings(key_name="TEST_API_KEY")
    save(path, cfg)
    assert load(path).configured
    assert "secret-test-token" not in path.read_text()
    for endpoint in ("ftp://x", "https://secret@test.com", "https://test.com?key=x"):
        with pytest.raises(ValueError):
            save(path, replace(cfg, endpoint=endpoint))
    assert load(path) == cfg


def test_offline(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_MODELS", str(tmp_path))

    class Offline:
        def open(self, *args, **kwargs):
            raise TimeoutError()

    monkeypatch.setattr("forexam.services.health.build_opener", lambda *_: Offline())
    assert probe() == (False, "待检测")
    tag = tmp_path / "manifests/registry.ollama.ai/library/bge-m3/latest"
    tag.parent.mkdir(parents=True)
    tag.touch()
    assert probe() == (False, "已下载")


def test_ui(tmp_path):
    app = QApplication.instance() or QApplication([])
    path = tmp_path / "config.json"
    save(path, Settings(directory=str(tmp_path / "initial")))
    w = Window(path)
    w.show()
    QThreadPool.globalInstance().waitForDone()
    app.processEvents()
    assert not w.busy
    for b in w.nav:
        b.click()
        app.processEvents()
        assert b.isChecked()
    field = lambda: w.scroll.widget().findChild(QLineEdit, "model")
    field().setText("test-model")
    w.theme()
    assert field().text() == "test-model"
    toggle = next(
        b for b in w.scroll.widget().findChildren(QCheckBox) if "增强混合" in b.text()
    )
    assert toggle.isChecked()
    toggle.click()
    w.scroll.widget().findChild(QPushButton, "primary").click()
    assert w.index == 0
    assert not load(path).advanced_rag and load(path).english_search

    def accept():
        dlg = app.activeModalWidget()
        dlg.setTextValue("离散数学")
        dlg.accept()

    QTimer.singleShot(20, accept)
    w.create()
    assert w.library.courses()[0][0] == "离散数学"
    initial = w.cfg
    w.apply(replace(initial, directory=str(tmp_path / "second")))
    assert not w.library.courses()
    w.apply(initial)
    w.close()
    assert load(path).geometry
    restored = Window(path)
    assert restored.library.courses()[0][0] == "离散数学"
    assert restored.cfg.model == "test-model" and restored.cfg.dark
    QThreadPool.globalInstance().waitForDone()
    app.processEvents()
    restored.close()


def test_entrypoint(tmp_path):
    import subprocess
    import sys

    script = """
import sys
from pathlib import Path
from PySide6.QtCore import QTimer
from forexam import __main__ as entry
entry.LOCAL = Path(sys.argv[1])
entry.report = sys.__excepthook__
class SmokeWindow(entry.Window):
    def show(self):
        super().show()
        QTimer.singleShot(50,self.close)
entry.Window = SmokeWindow
sys.exit(entry.main())
"""
    save(tmp_path / "settings.json", Settings(directory=str(tmp_path / "data")))
    subprocess.run(
        [sys.executable, "-c", script, str(tmp_path)], check=True, timeout=25
    )
    assert load(tmp_path / "settings.json").geometry
    assert not (tmp_path / "instance.lock").exists()
