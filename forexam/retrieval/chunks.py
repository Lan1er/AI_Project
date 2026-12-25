"""Split long passages without losing page and paragraph locations."""

import re
from functools import lru_cache

LIMIT = 520
OVERLAP = 72
VERSION = "v1-520-72"


def split(text):
    text = text.strip()
    start = 0
    while len(text) - start > LIMIT:
        end = start + LIMIT
        matches = list(
            re.finditer(r"[。！？!?；\n]|\.\s", text[start + LIMIT // 2 : end])
        )
        if matches:
            end = start + LIMIT // 2 + matches[-1].end()
        yield text[start:end]
        start = end - OVERLAP
    if text[start:].strip():
        yield text[start:]


def chunks(parts):
    # Keep PDF pages and slides independent. Pack short Word blocks together.
    pending = []

    def flush():
        if pending:
            loc = pending[0][0]
            if len(pending) > 1:
                loc += " 至 " + pending[-1][0]
            for piece in split("\n".join(text for _, text in pending)):
                if piece.strip():
                    yield loc, piece
            pending.clear()

    for location, text in parts:
        text = text.strip()
        if not text:
            continue
        word = location.startswith("正文块 ")
        if not word or sum(len(t) + 1 for _, t in pending) + len(text) > LIMIT:
            yield from flush()
        pending.append((location, text))
        if not word:
            yield from flush()
    yield from flush()


@lru_cache(maxsize=1)
def tokenizer():
    import jieba

    segmenter = jieba.Tokenizer()
    segmenter.initialize()
    return segmenter


def tokens(text):
    normalized = text.casefold()
    return [
        w
        for w in tokenizer().cut_for_search(normalized, HMM=False)
        if w.isalnum()
        and w
        not in {
            "的",
            "了",
            "是",
            "与",
            "和",
            "什么",
            "如何",
            "为什么",
            "吗",
            "有",
            "在",
            "请",
        }
    ]
