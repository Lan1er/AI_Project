"""Run from the project root with the Windows build environment."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from PIL.ImageQt import fromqpixmap
from PyInstaller.__main__ import run
from PySide6.QtWidgets import QApplication

from forexam import __version__
from forexam.ingestion.office import tika_jar
from forexam.ui.art import logo


def bundle():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication([])
    target = Path("build")
    target.mkdir(exist_ok=True)
    ico = target / "ForExam.ico"
    fromqpixmap(logo()).save(ico, sizes=[(n, n) for n in [16, 24, 32, 48, 64]])
    tika = tika_jar().resolve()
    if not tika.is_file():
        raise FileNotFoundError("请设置 FOREXAM_TIKA_JAR 或在 tools 下放置 Tika JAR")
    version = tuple(map(int, __version__.split("."))) + (0,)  # noqa: RUF048
    info = target / "version.txt"
    info.write_text(
        f"""VSVersionInfo(ffi=FixedFileInfo(filevers={version},prodvers={version},mask=63,flags=0,OS=262148,fileType=1,subtype=0,date=(0,0)),kids=[StringFileInfo([StringTable('040904B0',[StringStruct('FileDescription','ForExam'),StringStruct('ProductName','ForExam'),StringStruct('ProductVersion','{__version__}'),StringStruct('FileVersion','{__version__}')])]),VarFileInfo([VarStruct('Translation',[1033,1200])])])"""
    )
    args = [
        "--name",
        "ForExam",
        "--windowed",
        "--onedir",
        "--noupx",
        "--noconfirm",
        "--paths",
        ".",
        "--specpath",
        str(target),
        "--icon",
        str(ico.resolve()),
        "--version-file",
        str(info.resolve()),
        "--add-data",
        f"{tika};.",
    ]
    for pkg in (
        "rapidocr",
        "jieba",
        "langchain_core",
        "langgraph",
        "langgraph.checkpoint",
        "langgraph.prebuilt",
    ):
        args.extend(["--collect-all", pkg])
    for pkg in (
        "langchain-core",
        "langgraph",
        "langsmith",
        "qdrant-client",
        "rapidocr",
        "onnxruntime",
    ):
        args.extend(["--copy-metadata", pkg])
    for pkg in (
        "pytest",
        "IPython",
        "tkinter",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebEngineQuick",
        "torch",
        "tensorflow",
        "scipy",
        "pandas",
        "notebook",
        "jupyter",
    ):
        args.extend(["--exclude-module", pkg])
    args.append(str(Path("packaging/desktop.py").resolve()))
    run(args)
    app.quit()


if __name__ == "__main__":
    bundle()
