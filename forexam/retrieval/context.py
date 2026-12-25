"""Expand evidence without crossing source locations or the original text budget."""

from .chunks import LIMIT, OVERLAP
from .index import sql

MAX_REFS = 5
SIDE = 140


def adjacent(left, right):
    """Return the length shared by two overlapping chunks, ignoring edge spaces."""
    for size in range(min(OVERLAP, len(left), len(right)), 0, -1):
        if left[-size:] == right[:size]:
            return size
    return 0


def expand_context(index, refs, excerpts):
    """Add only contiguous text within the same document revision and page."""
    budget = MAX_REFS * LIMIT - sum(len(e["内容"]) for e in excerpts)
    selected = {r.get("chunk_id") for r in refs}
    if budget <= 0 or not any(selected):
        return
    with sql(index.files.live, True) as db:
        for ref, excerpt in zip(refs, excerpts, strict=True):
            pid = ref.get("chunk_id")
            if not pid or budget <= 0:
                continue
            pieces = dict(
                db.execute(
                    """SELECT id, body FROM chunks WHERE id BETWEEN ? AND ?
                AND doc=? AND fingerprint=? AND loc=?""",
                    (
                        pid - 1,
                        pid + 1,
                        ref["document_id"],
                        ref["digest"],
                        ref["location"],
                    ),
                )
            )
            center = excerpt["内容"]
            if pieces.get(pid) != center:
                continue
            for other in (pid - 1, pid + 1):
                if other in selected or other not in pieces or budget <= 0:
                    continue
                neighbor = pieces[other]
                left, right = (neighbor, center) if other < pid else (center, neighbor)
                shared = adjacent(left, right)
                if not shared:
                    continue
                size = min(budget, SIDE)
                if other < pid:
                    extra = neighbor[:-shared][-size:]
                    excerpt["内容"] = extra + excerpt["内容"]
                else:
                    extra = neighbor[shared:][:size]
                    excerpt["内容"] += extra
                budget -= len(extra)
                ref["added_chars"] = ref.get("added_chars", 0) + len(extra)
                selected.add(other)
