import sys

import pytest
from PySide6.QtWidgets import QMessageBox

from forexam import __main__ as entry
from forexam.ingestion.office import tika_jar
from forexam.storage.config import Settings, load, profile_root, save
from forexam.storage.library import Library


def test_portable_paths(tmp_path, monkeypatch):
    monkeypatch.delenv("FOREXAM_PREVIOUS_SETTINGS", raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "ForExam.exe"))
    assert entry.previous_settings() is None
    binary = tmp_path / "dist" / "ForExam" / "ForExam.exe"
    monkeypatch.setattr(sys, "executable", str(binary))
    assert entry.previous_settings() == tmp_path / ".local" / "settings.json"
    custom = tmp_path / "previous.json"
    monkeypatch.setenv("FOREXAM_PREVIOUS_SETTINGS", str(custom))
    assert entry.previous_settings() == custom
    monkeypatch.delenv("FOREXAM_TIKA_JAR", raising=False)
    monkeypatch.setenv("FOREXAM_ENV", str(tmp_path))
    assert tika_jar().parent == tmp_path / "tools"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert tika_jar().parent == tmp_path
    monkeypatch.setenv("FOREXAM_TIKA_JAR", str(tmp_path / "custom.jar"))
    assert tika_jar() == tmp_path / "custom.jar"


def test_frozen_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert profile_root() == tmp_path / "ForExam"


@pytest.mark.parametrize(
    "choice", [QMessageBox.Cancel, QMessageBox.Yes, QMessageBox.No]
)
def test_first_launch(tmp_path, monkeypatch, choice):
    source = tmp_path / "previous.json"
    target = tmp_path / "current.json"
    cfg = Settings(directory=str(tmp_path / "existing"), dark=True)
    save(source, cfg)
    db = Library(cfg.directory)
    cid = db.create("保留课程")
    data = db.path.read_bytes()
    monkeypatch.setattr(QMessageBox, "question", lambda *_: choice)
    entry.offer_existing(target, source)
    assert target.exists() == (choice != QMessageBox.Cancel)
    if target.exists():
        assert load(target) == (cfg if choice == QMessageBox.Yes else Settings())
        monkeypatch.setattr(QMessageBox, "question", lambda *_: pytest.fail("重复提示"))
        entry.offer_existing(target, source)
    assert db.path.read_bytes() == data
    assert db.catalogue()[0][0] == cid
    assert load(source) == cfg
