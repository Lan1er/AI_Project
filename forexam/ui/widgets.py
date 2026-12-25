from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .art import icon


def label(text, kind=""):
    w = QLabel()
    w.setTextFormat(Qt.PlainText)
    w.setText(text)
    w.setObjectName(kind)
    return w


def button(text, fn, kind="", symbol="", color="#75809a"):
    w = QPushButton(text)
    w.setObjectName(kind)
    w.setCursor(Qt.PointingHandCursor)
    if symbol:
        w.setIcon(icon(symbol, color))
        w.setIconSize(QSize(19, 19))
    w.clicked.connect(fn)
    return w


def box(kind="", horizontal=False, pad=0, gap=10):
    w = QFrame() if kind else QWidget()
    w.setObjectName(kind)
    layout = (QHBoxLayout if horizontal else QVBoxLayout)(w)
    layout.setContentsMargins(pad, pad, pad, pad)
    layout.setSpacing(gap)
    return w, layout


def row(*parts):
    w, h = box(horizontal=True)
    for p in parts:
        if p is None:
            h.addStretch()
        else:
            h.addWidget(p)
    return w


def rule():
    w = label("", "rule")
    w.setFixedHeight(1)
    return w
