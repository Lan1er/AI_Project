import os
import subprocess
from pathlib import Path


def table_text(table):
    return "\n".join(
        "  |  ".join(cell.text.strip() for cell in row.cells) for row in table.rows
    )


def word(path, progress):
    import docx
    from docx.table import Table

    doc = docx.Document(path)
    for i, part in enumerate(doc.iter_inner_content(), 1):
        if i % 50 == 1:
            progress(f"读取正文 · 第 {i} 块")
        table = isinstance(part, Table)
        text = table_text(part) if table else part.text
        if text.strip():
            yield f"正文块 {i}" + (" · 表格" if table else ""), text


def shape_text(shapes):
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    for shape in shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from shape_text(shape.shapes)
        elif shape.has_text_frame:
            yield shape.text
        elif shape.has_table:
            yield table_text(shape.table)


def slides(path, progress):
    from pptx import Presentation

    deck = Presentation(path)
    for i, slide in enumerate(deck.slides, 1):
        progress(f"幻灯片 {i} / {len(deck.slides)}")
        texts = list(shape_text(slide.shapes))
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame
            if notes and notes.text.strip():
                texts.append("演讲者备注\n" + notes.text)
        yield f"幻灯片 {i}", "\n".join(t.strip() for t in texts if t.strip())


def tika_jar():
    import sys

    override = os.getenv("FOREXAM_TIKA_JAR")
    if override:
        return Path(override).expanduser()
    name = "tika-app-3.4.0.jar"
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / name
    project = Path(__file__).resolve().parents[2]
    local = project / ".local" / "runtime.txt"
    runtime = os.getenv("FOREXAM_ENV")
    if not runtime and local.is_file():
        runtime = local.read_text(encoding="utf-8-sig").strip()
    return Path(runtime or project) / "tools" / name


def legacy(path, progress):
    progress("使用 Apache Tika 提取旧版 Office 正文")
    jar = tika_jar()
    if not jar.is_file():
        raise ValueError("未找到 Apache Tika，请检查 FOREXAM_TIKA_JAR")
    try:
        result = subprocess.run(
            [
                "java",
                "-Xmx512m",
                "-Dfile.encoding=UTF-8",
                "-jar",
                str(jar),
                "-t",
                str(path.resolve()),
            ],
            check=False,
            capture_output=True,
            timeout=100,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except FileNotFoundError:
        raise ValueError("解析旧版 Office 需安装 Java") from None
    except subprocess.TimeoutExpired:
        raise ValueError("旧版文档解析超时") from None
    if result.returncode:
        raise ValueError("旧版文档无法读取，请确认文件完整或另存为新版格式")
    yield "全文 · 旧版 Office", result.stdout.decode("utf-8-sig")
