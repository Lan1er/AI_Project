"""Render trusted UI markup with untrusted user and model text escaped."""

from html import escape

from markdown_it import MarkdownIt

from ..graphs.qa import CITE
from .formulas import prepare

MARKDOWN = (
    MarkdownIt("commonmark", {"html": False, "breaks": True})
    .disable(["image", "link", "autolink"])
    .enable("table")
)


def user(text, dark):
    bg = "#38335f" if dark else "#f0eeff"
    return f'<table align="right" cellspacing="0" cellpadding="11" bgcolor="{bg}"><tr><td>{escape(text).replace(chr(10), "<br>")}</td></tr></table><br>'


def answer(turn, index, dark):
    accent = "#beb4ff" if dark else "#594bcb"
    muted = "#a2abca" if dark else "#6c7491"

    def link(number, text):
        return f'<a style="color:{accent};text-decoration:none" href="source:{index}/{number - 1}">{text}</a>'

    def cite(match):
        number = int(match[1])
        if 1 <= number <= len(turn.refs):
            return link(number, f"<b>[{number}]</b>")
        return match.group()

    body, images = prepare(turn.answer, dark)
    text = CITE.sub(cite, MARKDOWN.render(body))
    for placeholder, image in images.items():
        text = text.replace(placeholder, image)
    used = sorted(
        {int(n) for n in CITE.findall(turn.answer) if 1 <= int(n) <= len(turn.refs)}
    )
    sources = []
    for n in used:
        ref = turn.refs[n - 1]
        sources.append(
            link(n, f"[{n}] {escape(ref['source'])} · {escape(ref['location'])}")
        )
    meta = [turn.model or "本地检查", turn.notice]
    if turn.model:
        meta.append(f"{turn.elapsed:.1f} 秒")
    if turn.tokens:
        meta.append(f"{turn.tokens:,} tokens")
    note = " &nbsp; · &nbsp; ".join(escape(item) for item in meta if item)
    if turn.refs or turn.trace:
        note += f' &nbsp; · &nbsp; <a style="color:{accent}" href="trace:{index}">检索详情</a>'
    if sources:
        text += "<p>" + "<br>".join(sources) + "</p>"
    return f'<p style="color:{accent}"><b>ForExam</b></p>{text}<p style="font-size:12px;color:{muted};margin-bottom:24px">{note}</p>'


def render(turns, dark):
    return "".join(
        user(t.question, dark) + answer(t, i, dark) for i, t in enumerate(turns)
    )
