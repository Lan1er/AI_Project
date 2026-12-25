from html import escape

from PySide6.QtWidgets import (
    QDialog,
    QLineEdit,
    QTextBrowser,
    QVBoxLayout,
)

from ..retrieval.index import CourseIndex
from .index_tasks import run_task
from .preview import Preview
from .widgets import Picker, button, label, row


def update_index(parent, library, course, force=False):
    idx = CourseIndex(library, course)
    return run_task(
        parent,
        "重建课程索引" if force else "更新课程索引",
        lambda report, stop: idx.build(force, report, stop),
    )


class Search(QDialog):
    def __init__(self, parent, library, course, topic, scope, ready):
        super().__init__(parent)
        self.idx = CourseIndex(library, course)
        self.topic = topic
        self.setWindowTitle("本地资料检索")
        self.resize(790, 590)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        layout.addWidget(label("检索课程原文", "head"))
        heading = label(scope, "muted")
        heading.setWordWrap(True)
        layout.addWidget(heading)
        self.query = QLineEdit()
        self.query.setMaxLength(500)
        self.query.setPlaceholderText("输入问题或关键词，按 Enter 检索")
        self.query.setClearButtonEnabled(True)
        self.mode = Picker()
        self.mode.setMinimumWidth(158)
        self.mode.addItem("增强混合", "advanced")
        self.mode.addItem("基础混合", "hybrid")
        self.mode.addItem("语义检索", "dense")
        self.mode.addItem("关键词 BM25", "keyword")
        if not ready:
            self.mode.setCurrentIndex(self.mode.findData("keyword"))
        self.limit = Picker()
        self.limit.setMinimumWidth(110)
        for count in (6, 12, 20):
            self.limit.addItem(f"前 {count} 段", count)
        go = button("检索", self.search, "primary")
        go.setAutoDefault(False)
        layout.addWidget(row(self.query, self.mode, self.limit, go))
        self.query.returnPressed.connect(self.search)
        self.results = QTextBrowser()
        self.results.setOpenLinks(False)
        self.results.anchorClicked.connect(self.open_hit)
        self.results.setReadOnly(True)
        self.results.setPlaceholderText(
            "增强混合检索会根据语义、关键词覆盖和片段重复程度重排。\n\n可切换至基础混合检索对照结果。所有检索均在本机进行。"
        )
        layout.addWidget(self.results)
        self.footer = label("仅搜索已建立索引的资料", "muted")
        layout.addWidget(self.footer)

    def open_hit(self, url):
        hit = self.hits[int(url.path())]
        db = self.idx.library
        doc = next(d for d in db.documents(self.idx.course) if d.id == hit.doc)
        dlg = Preview(self, doc, db.sections(hit.doc))
        dlg.view.find("【" + hit.location.split(" 至 ")[0] + "】")
        prefix = next(
            (line.strip() for line in hit.text.splitlines() if line.strip()), ""
        )
        if prefix:
            dlg.view.find(prefix[:50])
        dlg.exec()
        dlg.deleteLater()

    def search(self):
        query = self.query.text().strip()
        if not query:
            self.query.setFocus()
            return
        mode = self.mode.currentData()
        count = self.limit.currentData()
        method = self.mode.currentText()
        self.results.clear()
        self.footer.setText("仅搜索已建立索引的资料")
        hits = run_task(
            self,
            "检索资料",
            lambda report, stop: self.idx.search(
                query, self.topic, mode, limit=count, progress=report, stop=stop
            ),
        )
        if hits is None:
            return
        self.hits = hits
        lines = []
        for n, hit in enumerate(hits, 1):
            details = []
            if hit.similarity is not None:
                details.append(f"余弦相似度 {hit.similarity:.3f}")
            if hit.dense_rank is not None:
                details.append(f"语义排名 {hit.dense_rank}")
            if hit.keyword_rank is not None:
                details.append(f"关键词排名 {hit.keyword_rank}")
            if hit.term_count:
                matches = escape("、".join(hit.matched[:6]))
                details.append(f"命中词 {len(hit.matched)}/{hit.term_count}  {matches}")
            content = escape(hit.text).replace("\n", "<br>")
            lines.append(
                f'<p><a href="hit:{n - 1}" style="color:#8474ee;text-decoration:none"><b>{n}. &nbsp; {escape(hit.filename)} &nbsp; · &nbsp; {escape(hit.location)} &nbsp; ↗</b></a></p>'
                f'<p style="line-height:145%">{content}</p>'
                f'<p style="font-size:12px;color:#8892ac;margin-bottom:25px">{" &nbsp; / &nbsp; ".join(details)}</p>'
            )
        self.results.setHtml("".join(lines) or "未找到匹配内容，试试其他关键词。")
        self.footer.setText(
            f"{method}    ·    {len(hits)} 个候选片段    ·    点击文件名查看上下文"
        )
