"""Storage for the active library only. Document and vector deletion stay separate."""

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox

from ..retrieval.index import CourseIndex
from .index_tasks import run_task
from .knowledge import confirmed, limited_combo, size_text
from .search import update_index
from .widgets import box, button, label, row, rule


def storage(window, v):
    db = window.library
    source = db.path
    courses = db.catalogue()
    indexes = {cid: CourseIndex(db, cid) for cid, _, _ in courses}
    card, layout = box("card", pad=20, gap=12)
    layout.addWidget(
        row(
            label("本地资料库", "head"),
            None,
            button(
                "打开目录",
                lambda: QDesktopServices.openUrl(
                    QUrl.fromLocalFile(str(source.parent))
                ),
                "outline",
            ),
            button("切换目录", lambda: window.navigate(8), "outline"),
        )
    )
    path = label(str(source.parent), "muted")
    path.setWordWrap(True)
    layout.addWidget(path)
    layout.addWidget(
        row(
            label("原件副本、解析文本与课程记录"),
            None,
            label(size_text(source.stat().st_size), "pill"),
        )
    )
    v.addWidget(card)
    card, layout = box("card", pad=20, gap=12)
    picker = limited_combo()
    picker.addItem("全部课程", None)
    for term in sorted({term for _, _, term in courses if term}):
        picker.addItem(f"学期  /  {term}", term)
    for cid, name, term in courses:
        picker.addItem(f"{term}  /  {name}" if term else name, cid)
    layout.addWidget(row(label("索引管理", "head"), picker))
    layout.addWidget(rule())
    dense = label("", "pill")
    lexical = label("", "pill")
    layout.addWidget(row(label("BGE-M3 向量  ·  Qdrant"), None, dense))
    layout.addWidget(row(label("知识片段与 BM25 关键词索引"), None, lexical))
    info = label("", "muted")
    info.setWordWrap(True)
    layout.addWidget(info)

    def selection():
        key = picker.currentData()
        if isinstance(key, str):
            return [indexes[cid] for cid, _, term in courses if term == key]
        return list(indexes.values()) if key is None else [indexes[key]]

    def refresh():
        selected = selection()
        summaries = [idx.summary() for idx in selected]
        vectors = sum(s.vectors for s in summaries)
        text = sum(s.keywords for s in summaries)
        dense.setText(size_text(vectors))
        lexical.setText(size_text(text))
        docs = sum(len(idx.sources()) for idx in selected)
        count = sum(len(s.counts) for s in summaries if s.ready)
        chunks = sum(sum(s.counts.values()) for s in summaries if s.ready)
        info.setText(
            f"已向量化 {count} / {docs} 份资料，含 {chunks:,} 个向量。清理索引保留课程、文件及解析文本。"
        )
        enabled = not window.imports.task
        rebuild.setEnabled(
            enabled and isinstance(picker.currentData(), int) and docs > 0
        )
        clear_vectors.setEnabled(enabled and vectors > 0)
        clear_all.setEnabled(enabled and vectors + text > 0)

    def clear(vectors_only):
        selected = selection()
        data = [idx.summary() for idx in selected]
        amount = sum(s.vectors + (0 if vectors_only else s.keywords) for s in data)
        kind = "向量" if vectors_only else "向量和关键词索引"
        if not confirmed(
            window,
            f"清空「{picker.currentText()}」的{kind}？预计移除 {size_text(amount)}。\n\n保留原件副本、解析文本和本地模型。之后可重新生成索引。",
        ):
            return

        def clean(report, stop):
            total = 0
            for n, idx in enumerate(selected, 1):
                report(f"清理课程 {n} / {len(selected)}")
                total += idx.clear(vectors_only)
            return total

        removed = run_task(window, "清理检索数据", clean, False)
        refresh()
        if removed is not None:
            QMessageBox.information(
                window,
                "清理完成",
                f"索引文件减少 {size_text(removed)}，原始资料已保留。",
            )

    def recreate():
        if not confirmed_rebuild(window, picker.currentText()):
            return
        count = update_index(window, db, picker.currentData(), True)
        refresh()
        window.refresh()
        if count is not None:
            QMessageBox.information(
                window, "重建完成", f"已重建 {count} 份资料的索引。"
            )

    rebuild = button("重建该课程索引", recreate, "outline")
    clear_vectors = button("清空向量库", lambda: clear(True), "danger")
    clear_all = button("清空全部索引", lambda: clear(False), "danger")
    layout.addWidget(row(rebuild, None, clear_vectors, clear_all))
    layout.addWidget(
        label("选中单门课程可重建索引。只清空向量时，仍可使用关键词检索。", "muted")
    )
    v.addWidget(card)
    picker.currentIndexChanged.connect(refresh)
    refresh()


def confirmed_rebuild(parent, name):
    return (
        QMessageBox.question(
            parent,
            "重建索引",
            f"使用本地 BGE-M3 重新处理「{name}」的全部资料？\n完成前原索引仍会保留。",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        == QMessageBox.Yes
    )
