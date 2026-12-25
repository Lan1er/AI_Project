from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QFileDialog, QLineEdit, QMessageBox

from .art import books, icon
from .widgets import box, button, label, row, rule


def banner(window):
    panel, h = box("hero", True, 0, 0)
    h.setContentsMargins(29, 4, 16, 4)
    content, v = box(gap=12)
    v.addStretch()
    v.addWidget(label("今天，学点什么？", "white"))
    v.addWidget(label("按课程整理复习资料，从这里开始。", "light"))
    v.addSpacing(4)
    v.addWidget(
        button(" 新建课程", window.create, "cta", "plus", "#5444c9"), 0, Qt.AlignLeft
    )
    v.addStretch()
    h.addWidget(content, 1)
    art = label("")
    art.setPixmap(books())
    h.addWidget(art)
    return panel


def course_list(window, home=False):
    courses = window.library.courses()
    card, v = box("card", pad=22, gap=15)
    title = label("最近创建" if home else "全部课程", "head")
    action = (
        button("查看全部  ›", lambda: window.navigate(1))
        if home
        else button(" 新建课程", window.create, "primary", "plus", "white")
    )
    v.addWidget(row(title, label(str(len(courses)), "pill"), None, action))
    v.addWidget(rule())
    if not courses:
        v.addStretch()
        image = label("")
        image.setPixmap(icon("book", "#958aeb").pixmap(40, 40))
        v.addWidget(image, 0, Qt.AlignCenter)
        v.addWidget(label("还没有课程"), 0, Qt.AlignCenter)
        v.addWidget(label("新建课程后，会在这里显示。", "muted"), 0, Qt.AlignCenter)
        v.addStretch()
    ids = {name: cid for cid, name, _ in window.library.catalogue()}
    for name, created, count in courses[:3] if home else courses:
        mark = label("")
        mark.setPixmap(icon("book", "#8577e9").pixmap(24, 24))
        text = label(name)
        text.setToolTip(name)
        text.setWordWrap(True)
        from PySide6.QtWidgets import QSizePolicy

        text.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        go = button("", lambda _, cid=ids[name]: window.open_course(cid), "", "arrow")
        go.setToolTip("打开课程")
        info = row(mark, text, label(f"{count} 份资料   ·   {created}", "muted"), go)
        info.layout().setStretch(1, 1)
        v.addWidget(info)
    if courses:
        v.addStretch()
    card.setMinimumHeight(276)
    return card


def status(window):
    card, v = box("card", pad=20, gap=13)
    refresh = button("", window.refresh, "", "refresh")
    refresh.setToolTip("重新检测本地服务")
    v.addWidget(row(label("运行状态", "head"), None, refresh))
    v.addWidget(rule())
    online, model = window.health
    items = [
        ("Ollama", "检测中" if online is None else "已连接" if online else "未连接"),
        ("BGE-M3", model),
        ("云端密钥", "已配置" if window.cfg.configured else "未配置"),
        ("SQLite", "就绪"),
    ]
    for title, value in items:
        dot = label("●")
        color = (
            "#27b68d"
            if value in ("已配置", "已连接", "可用", "就绪")
            else "#eeaa46"
            if value.startswith("未")
            else "#9286ef"
        )
        dot.setStyleSheet(f"color:{color};font-size:11px")
        v.addWidget(row(dot, label(title), None, label(value, "muted")))
    v.addStretch()
    v.addWidget(rule())
    v.addWidget(button("模型设置   ›", lambda: window.navigate(8)))
    card.setFixedWidth(264)
    return card


def home(window, v):
    v.addWidget(banner(window))
    body, h = box(horizontal=True, gap=18)
    h.addWidget(course_list(window, True), 1)
    h.addWidget(status(window))
    v.addWidget(body, 1)


def settings(window, v):
    cfg = window.cfg
    card, layout = box("card", pad=23, gap=13)
    layout.addWidget(label("云端模型", "head"))
    layout.addWidget(
        label(
            "密钥从环境变量读取。使用 AI 问答时会发送问题、近期对话及匹配的资料片段。",
            "muted",
        )
    )
    english_search = QCheckBox(
        "中文提问时辅助检索英文资料（按需额外调用一次云端模型提取英文检索词）"
    )
    english_search.setChecked(cfg.english_search)
    layout.addWidget(english_search)
    advanced_rag = QCheckBox(
        "AI 问答使用增强混合检索（本地重排、去重与同页上下文补全）"
    )
    advanced_rag.setChecked(cfg.advanced_rag)
    layout.addWidget(advanced_rag)
    fields = {}
    for key, title in [
        ("endpoint", "API 地址"),
        ("model", "模型名称"),
        ("key_name", "密钥变量名"),
        ("directory", "资料库目录"),
    ]:
        if key == "directory":
            layout.addWidget(rule())
            layout.addWidget(label("本地存储", "head"))
        name = label(title)
        name.setFixedWidth(100)
        edit = fields[key] = QLineEdit(getattr(cfg, key))
        edit.setObjectName(key)
        if key == "key_name":
            from PySide6.QtGui import QRegularExpressionValidator

            edit.setValidator(
                QRegularExpressionValidator("[A-Za-z_][A-Za-z0-9_]*", edit)
            )
        line = row(name, edit)
        if key == "directory":

            def choose():
                chosen = QFileDialog.getExistingDirectory(
                    window, "选择资料库目录", fields["directory"].text()
                )
                if chosen:
                    fields["directory"].setText(str(Path(chosen)))

            line.layout().addWidget(button("浏览", choose, "outline"))
        layout.addWidget(line)
    layout.addWidget(
        label(
            "切换目录将打开另一套资料库，原有数据保留在原目录，不会自动迁移。", "muted"
        )
    )

    def commit():
        new = replace(
            window.cfg,
            english_search=english_search.isChecked(),
            advanced_rag=advanced_rag.isChecked(),
            **{k: e.text().strip() for k, e in fields.items()},
        )
        if (
            new.directory != window.cfg.directory
            and QMessageBox.question(
                window,
                "切换资料库",
                "原资料不会迁移。确认切换到所选目录？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return
        window.apply(new)
        window.navigate(0)

    layout.addWidget(row(None, button("保存设置", commit, "primary")))
    v.addWidget(card)
    v.addWidget(
        label(
            "本地模型服务   ·   127.0.0.1:11434     /     BGE-M3     ·     在首页刷新运行状态",
            "muted",
        )
    )
