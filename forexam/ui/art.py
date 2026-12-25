from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

paths = {
    "home": "M3 10 12 3 21 10V21H15V14H9V21H3Z",
    "book": "M12 6Q7 3 2 5V19Q7 17 12 20Q17 17 22 19V5Q17 3 12 6V20",
    "chat": "M3 5Q3 3 5 3H19Q21 3 21 5V16Q21 18 19 18H9L3 22Z M8 9H16M8 13H13",
    "pen": "M4 16 17 3 21 7 8 20 3 21Z M14 6 18 10 M13 21H21",
    "exam": "M8 5H4V21H20V5H16 M8 3H16V7H8Z M8 12H16 M8 16H13",
    "mark": "M5 3H19V21L12 16L5 21Z M10 8L14 12 M14 8L10 12",
    "stats": "M4 20V12H7V20Z M11 20V4H14V20Z M18 20V9H21V20Z",
    "drive": "M3 13 6 5H18L21 13V19H3Z M3 13H21M16 16H18",
    "settings": "M10 3H14L15 5L18 6L20 6L22 10L20 12L22 15L20 18L17 18L15 20L14 22H10L9 20L6 18H4L2 15L4 12L2 10L4 6H6L9 5Z M16 12A4 4 0 1 1 8 12A4 4 0 1 1 16 12",
    "refresh": "M20 9A8 8 0 1 0 19 17M20 4V10H14",
    "plus": "M12 5V19 M5 12H19",
    "moon": "M20 15A9 9 0 0 1 9 3A9.4 9.4 0 1 0 20 15Z",
    "sun": "M17 12A5 5 0 1 1 7 12A5 5 0 1 1 17 12 M12 1V3M12 21V23M1 12H3M21 12H23M4 4L6 6M18 18L20 20M20 4L18 6M6 18L4 20",
    "stack": "M2 8 12 3 22 8 12 13Z M2 12L12 17L22 12 M2 16L12 21L22 16",
    "arrow": "M3 12H21M14 5L21 12L14 19",
}


def svg(body, w, h):
    pix = QPixmap(w * 2, h * 2)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    QSvgRenderer(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">{body}</svg>'.encode()
    ).render(p)
    p.end()
    pix.setDevicePixelRatio(2)
    return pix


def icon(name, color="#75809a"):
    return QIcon(
        svg(
            f'<path d="{paths[name]}" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" fill="none"/>',
            24,
            24,
        )
    )


def logo():
    return svg(
        '<rect width="36" height="36" rx="11" fill="#6255e8"/><path fill="white" d="M8 9L17 12V28L8 24ZM19 12L28 8V14L19 18ZM19 20L26 17V22L19 26Z"/>',
        36,
        36,
    )


def books():
    layers = ""
    for x, y, top, side in [
        (35, 103, "#adacff", "#6552d8"),
        (51, 76, "#ffcd74", "#e98b41"),
        (30, 47, "#8b8aff", "#5542d3"),
    ]:
        layers += f"""<g transform="translate({x} {y})">
        <path d="M6 0L107 -27L191 7V28L84 59L4 23Q-6 18 6 0" fill="{side}"/>
        <path d="M84 38L188 9Q184 16 188 24L84 54Q78 47 84 38" fill="#fffaf4"/>
        <path d="M89 44L184 17M89 48L184 21" stroke="#dad9ee"/>
        <path d="M5 0L107 -30L192 5L82 38Z" fill="{top}"/>
        <path d="M14 5L114 -26" stroke="white" opacity=".52"/>
        <path d="M18 13L49 27M18 17L38 26" stroke="#ffffff" opacity=".7" stroke-width="2"/>
        </g>"""
    return svg(
        """<ellipse cx="142" cy="141" rx="114" ry="22" fill="#352794" opacity=".34"/>
    <ellipse cx="143" cy="91" rx="135" ry="58" transform="rotate(-16 143 91)" stroke="#c5c1ff" opacity=".5" fill="none" stroke-dasharray="4 5"/>"""
        + layers
        + """
    <path d="M96 50L149 35L157 39L104 54Z" fill="#eeeaff"/>
    <path d="M177 74L193 70V101L185 97L177 106Z" fill="#ff795e"/>
    <path fill="#ffda81" d="M228 10Q229 25 244 26Q229 28 228 42Q225 28 212 26Q226 24 228 10M22 96L26 105L35 109L26 112L22 121L18 112L10 109L18 105Z"/>
    <circle cx="253" cy="85" r="5" fill="#a5f0df"/><circle cx="51" cy="18" r="4" fill="white"/>""",
        280,
        176,
    )
