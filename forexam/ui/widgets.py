from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .art import icon, svg


def label(text, kind=""):
    w = QLabel()
    w.setTextFormat(Qt.PlainText)
    w.setText(text)
    w.setObjectName(kind)
    return w


class ElidedLabel(QLabel):
    def __init__(self, text, kind=""):
        super().__init__()
        self.full_text = text
        self.setTextFormat(Qt.PlainText)
        self.setObjectName(kind)
        self.setToolTip(text)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setText(text)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.setText(
            self.fontMetrics().elidedText(self.full_text, Qt.ElideRight, self.width())
        )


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


class Picker(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.drawPixmap(
            self.width() - 27,
            self.height() // 2 - 8,
            svg(
                '<path d="M3 6L8 11L13 6" stroke="#9195b3" stroke-width="2" fill="none"/>',
                16,
                16,
            ),
        )
        p.end()


def limited_combo():
    field = Picker()
    field.setMinimumContentsLength(5)
    field.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    field.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    return field
