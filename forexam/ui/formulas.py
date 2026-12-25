"""Typeset math locally. No TeX subprocesses or remote images."""

import base64
import os
import re
from functools import lru_cache
from html import escape
from io import BytesIO

from ..storage.config import LOCAL

SPAN = re.compile(
    r"(?P<code>\x60\x60\x60.*?\x60\x60\x60|\x60[^\n\x60]*\x60)|\$\$(?P<block>.+?)\$\$|\\\[(?P<bracket>.+?)\\\]|\\\((?P<paren>.+?)\\\)|(?<!\\)\$(?P<inline>[^\n$]+?)\$",
    re.DOTALL,
)


@lru_cache(maxsize=128)
def formula(expr, dark):
    if len(expr) > 500 or re.search(
        r"\\(?:hspace|include|input|write|rule|genfrac)\b", expr
    ):
        return ""
    os.environ.setdefault("MPLCONFIGDIR", str(LOCAL / "math-cache"))
    try:
        from matplotlib.font_manager import FontProperties
        from matplotlib.mathtext import MathTextParser, math_to_image
        from PIL import Image

        font = FontProperties(size=12)
        latex = "$" + expr.strip().replace("\n", " ") + "$"
        layout = MathTextParser("path").parse(latex, dpi=144, prop=font)
        if layout.width > 3500 or layout.height > 600:
            return ""
        buf = BytesIO()
        math_to_image(
            latex,
            buf,
            prop=font,
            dpi=144,
            format="png",
            color="#eeeefb" if dark else "#22243a",
        )
        w, h = Image.open(buf).size
        scale = min(0.68, 550 / w)
        data = base64.b64encode(buf.getvalue()).decode("ascii")
        return f'<img width="{max(1, round(w * scale))}" height="{max(1, round(h * scale))}" src="data:image/png;base64,{data}">'
    except (
        ImportError,
        RuntimeError,
        ValueError,
        OverflowError,
        TypeError,
        ArithmeticError,
        OSError,
    ):
        return ""


def prepare(text, dark):
    images = {}

    def protect(m):
        if m["code"]:
            return m[0]
        expr = m["block"] or m["bracket"] or m["inline"] or m["paren"]
        image = formula(expr, dark) if len(images) < 48 else ""
        name = f"FXFORMULA{len(images)}END"
        images[name] = image or f"<code>{escape(m[0])}</code>"
        return name

    return SPAN.sub(protect, text), images
