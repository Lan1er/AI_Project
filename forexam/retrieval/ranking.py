"""Local reranking of a bounded BGE-M3 and FTS5 candidate pool."""

import re
from collections import Counter
from dataclasses import dataclass
from math import log

POOL = 32
# Remove question boilerplate at query time only. Existing FTS data stays valid.
FILLER = frozenset(
    [
        "a",
        "an",
        "the",
        "of",
        "in",
        "on",
        "for",
        "and",
        "is",
        "are",
        "was",
        "were",
        "do",
        "does",
        "to",
        "what",
        "how",
        "why",
        "which",
        "when",
        "where",
        "please",
        "explain",
        "describe",
        "define",
        "简述",
        "解释",
        "一下",
        "什么是",
        "请问",
        "介绍",
    ]
)


@dataclass(frozen=True)
class Hit:
    doc: int
    filename: str
    location: str
    text: str
    similarity: float | None
    keyword_rank: int | None
    pid: int = 0
    dense_rank: int | None = None
    matched: tuple[str, ...] = ()
    term_count: int = 0


def normalized(text):
    return re.sub(r"\s+", " ", text).strip()


def shingles(text):
    text = normalized(text)
    return {text[i : i + 5] for i in range(max(1, len(text) - 4))}


def overlap(a, b):
    common = len(a & b)
    return common / (len(a) + len(b) - common)


def reciprocal(rank):
    return 21 / (20 + rank) if rank else 0.0


def rerank(hits, terms, limit):
    """Combine normalized reciprocal ranks, cosine and rare-term coverage.

    Use running maximum text overlap for MMR. Never collapse distinct numeric
    variants just because most of their surrounding prose is identical.
    """
    counts = Counter(term for hit in hits for term in hit.matched)
    weights = {t: 1 + log((len(hits) + 1) / (n + 1)) for t, n in counts.items()}
    total = sum(weights.get(t, 1) for t in terms) or 1
    relevance = {}
    grams = {}
    penalty = {}
    texts = {}
    for hit in hits:
        coverage = sum(weights[t] for t in hit.matched) / total
        text = normalized(hit.text)
        # Distinguish the named concept from a page with the same words
        # scattered throughout it, without changing the evidence thresholds.
        phrase = len(terms) >= 2 and " ".join(terms) in text.casefold()
        relevance[hit.pid] = (
            0.35 * reciprocal(hit.dense_rank)
            + 0.20 * reciprocal(hit.keyword_rank)
            + 0.25 * coverage
            + 0.20 * max(0.0, hit.similarity or 0.0)
            + 0.12 * phrase
        )
        grams[hit.pid] = shingles(hit.text)
        texts[hit.pid] = text
        penalty[hit.pid] = 0.0

    pending = {h.pid: h for h in hits}
    selected = []
    while pending and len(selected) < limit:
        best = max(pending, key=lambda i: relevance[i] - penalty[i])
        chosen = pending.pop(best)
        selected.append(chosen)
        for pid in list(pending):
            if texts[best] == texts[pid]:
                del pending[pid]
                continue
            shared = overlap(grams[best], grams[pid])
            penalty[pid] = max(penalty[pid], 0.32 * shared)
    return selected
