"""Course-scoped dense and keyword retrieval, with a replaceable local encoder."""

import math
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from threading import Event

from .chunks import VERSION, chunks, tokens
from .embedding import DIM, LocalModel
from .files import SQL, VECTOR, Files, size
from .ranking import FILLER, POOL, Hit, rerank

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (digest TEXT, version TEXT);
CREATE TABLE IF NOT EXISTS chunks (id INTEGER PRIMARY KEY, doc INTEGER, fingerprint TEXT, loc TEXT, body TEXT);
CREATE INDEX IF NOT EXISTS by_doc ON chunks(doc);
CREATE VIRTUAL TABLE IF NOT EXISTS words USING fts5(terms);
"""


class Stopped(Exception):
    pass


@dataclass(frozen=True)
class Summary:
    counts: dict
    vectors: int
    keywords: int
    ready: bool


@contextmanager
def sql(folder, readonly=False):
    path = folder / SQL
    target = path.resolve().as_uri() + "?mode=ro" if readonly else str(path)
    with closing(sqlite3.connect(target, uri=readonly)) as db, db:
        yield db


@contextmanager
def dense(folder, name, create=False):
    from qdrant_client import QdrantClient, models

    with closing(QdrantClient(path=str(folder / VECTOR))) as client:
        if create:
            client.create_collection(
                name,
                vectors_config=models.VectorParams(
                    size=DIM, distance=models.Distance.COSINE
                ),
            )
        elif not client.collection_exists(name):
            raise ValueError("未找到课程向量集合，请重建索引")
        yield client


def forget(db, client, name, doc):
    ids = [r[0] for r in db.execute("SELECT id FROM chunks WHERE doc=?", (doc,))]
    if ids and client is not None:
        client.delete(name, points_selector=ids)
    db.execute(
        "DELETE FROM words WHERE rowid IN (SELECT id FROM chunks WHERE doc=?)", (doc,)
    )
    db.execute("DELETE FROM chunks WHERE doc=?", (doc,))


def lexical_ranks(db, docs, terms, limit):
    if not terms:
        return {}
    expr = " OR ".join(f'"{term}"' for term in terms)
    placeholders = ",".join("?" for _ in docs)
    rows = db.execute(
        f"""SELECT words.rowid FROM words JOIN chunks ON chunks.id=words.rowid
            WHERE words MATCH ? AND chunks.doc IN ({placeholders})
            ORDER BY bm25(words),words.rowid LIMIT ?""",
        (expr, *docs, limit),
    )
    return {row[0]: rank for rank, row in enumerate(rows, 1)}


def candidate_scores(client, name, vec, semantic, lexical):
    # BM25-only candidates need a real cosine for the evidence gate too.
    # Qdrant stores unit vectors for COSINE. Reuse the one query embedding.
    scores = dict(semantic)
    missing = lexical.keys() - semantic.keys()
    if missing:
        norm = math.hypot(*vec) or 1
        for point in client.retrieve(
            name, ids=list(missing), with_vectors=True, with_payload=False
        ):
            scores[point.id] = math.sumprod(vec, point.vector) / norm
    return scores


def candidates(db, docs, semantic, lexical, scores, terms):
    ranks = {pid: i for i, pid in enumerate(semantic, 1)}
    placeholders = ",".join("?" for _ in scores)
    rows = {
        pid: (doc, loc, body, indexed)
        for pid, doc, loc, body, indexed in db.execute(
            f"""SELECT chunks.id,doc,loc,body,terms FROM chunks
                JOIN words ON words.rowid=chunks.id WHERE chunks.id IN ({placeholders})""",
            tuple(scores),
        )
    }
    for pid in dict.fromkeys([*semantic, *lexical]):
        if pid not in rows:
            continue
        doc, loc, text, indexed = rows[pid]
        if doc not in docs:
            continue
        found = set(indexed.split())
        yield Hit(
            doc,
            docs[doc].name,
            loc,
            text,
            scores[pid],
            lexical.get(pid),
            pid,
            ranks.get(pid),
            tuple(t for t in terms if t in found),
            len(terms),
        )


class CourseIndex:
    def __init__(self, library, course, model=LocalModel):
        self.library = library
        self.course = course
        self.files = Files(library.path.parent, course)
        self.model = model

    def sources(self):
        with self.library.connect() as db:
            return dict(
                db.execute(
                    "SELECT id,digest FROM documents WHERE course_id=?", (self.course,)
                )
            )

    def summary(self):
        files = self.files
        files.check()
        folder = files.live
        if not folder.exists():
            folder = files.directory / "previous"
        counts = {}
        if (folder / SQL).exists():
            sources = self.sources()
            with sql(folder, True) as db:
                for doc, fingerprint, n in db.execute(
                    "SELECT doc,fingerprint,count(*) FROM chunks GROUP BY doc,fingerprint"
                ):
                    if doc in sources and sources[doc] == fingerprint:
                        counts[doc] = n
        vectors = size(folder / VECTOR)
        return Summary(
            counts, vectors, size(folder) - vectors, files.vector_file.is_file()
        )

    def clear(self, vectors_only=False):
        return self.files.clear(vectors_only)

    def discard(self, doc):
        from contextlib import nullcontext

        files = self.files
        files.recover()
        if not (files.live / SQL).is_file():
            return
        with sql(files.live, True) as db:
            if not db.execute("SELECT 1 FROM chunks WHERE doc=?", (doc,)).fetchone():
                return
            last = not db.execute(
                "SELECT 1 FROM chunks WHERE doc!=?", (doc,)
            ).fetchone()
        if last:
            files.clear()
            return
        with files.stage(True) as folder:
            vectors = (
                dense(folder, files.name)
                if files.vector_file.is_file()
                else nullcontext(None)
            )
            with sql(folder) as db, vectors as client:
                forget(db, client, files.name, doc)

    def build(self, force=False, progress=lambda msg: None, stop=None):
        stop = stop or Event()

        def check():
            if stop.is_set():
                raise Stopped()

        files = self.files
        files.recover()
        sources = self.sources()
        if not sources:
            raise ValueError("请先导入课程资料")
        check()
        progress("检查本机 Ollama 和 BGE-M3")
        encoder = self.model()
        reuse = (
            not force and files.vector_file.is_file() and (files.live / SQL).is_file()
        )
        old = {}
        if reuse:
            with sql(files.live, True) as db:
                reuse = db.execute("SELECT digest,version FROM meta").fetchone() == (
                    encoder.digest,
                    VERSION,
                )
                if reuse:
                    old = dict(
                        db.execute("SELECT DISTINCT doc,fingerprint FROM chunks")
                    )
        changed = {i for i in sources if i not in old or old[i] != sources[i]}
        removed = old.keys() - sources.keys()
        if not changed and not removed:
            return 0
        check()
        progress("准备本地索引")
        with files.stage(reuse) as folder:
            with sql(folder) as db, dense(folder, files.name, not reuse) as client:
                from qdrant_client.models import PointStruct

                db.executescript(SCHEMA)
                db.execute("DELETE FROM meta")
                db.execute("INSERT INTO meta VALUES(?,?)", (encoder.digest, VERSION))
                for doc in removed | (changed & old.keys()):
                    forget(db, client, files.name, doc)
                for n, doc in enumerate(sorted(changed), 1):
                    check()
                    parts = list(chunks(self.library.sections(doc)))
                    if not parts:
                        raise ValueError("有资料未提取到文字，请重新导入")
                    for offset in range(0, len(parts), 8):
                        check()
                        batch = parts[offset : offset + 8]
                        progress(
                            f"资料 {n}/{len(changed)}   ·   片段 {offset + 1}–{offset + len(batch)} / {len(parts)}"
                        )
                        vectors = encoder.embed([text for _, text in batch])
                        check()
                        points = []
                        for (loc, text), vector in zip(batch, vectors, strict=True):
                            pid = db.execute(
                                "INSERT INTO chunks(doc,fingerprint,loc,body) VALUES(?,?,?,?)",
                                (doc, sources[doc], loc, text),
                            ).lastrowid
                            db.execute(
                                "INSERT INTO words(rowid,terms) VALUES(?,?)",
                                (pid, " ".join(tokens(text))),
                            )
                            points.append(
                                PointStruct(
                                    id=pid,
                                    vector=vector,
                                    payload={"doc": doc, "location": loc},
                                )
                            )
                        client.upsert(files.name, points)
                if (
                    client.count(files.name).count
                    != db.execute("SELECT count(*) FROM chunks").fetchone()[0]
                ):
                    raise ValueError("索引数量异常，请执行完整重建")
            check()
            if sources != self.sources():
                raise ValueError("课程内容已改变，请重新更新")
        return len(changed)

    def search(
        self,
        query,
        topic=None,
        mode="hybrid",
        limit=6,
        progress=lambda msg: None,
        stop=None,
        document=None,
    ):
        from qdrant_client.models import FieldCondition, Filter, MatchAny

        files = self.files
        files.recover()
        summary = self.summary()
        docs = {
            d.id: d
            for d in self.library.documents(self.course)
            if d.id in summary.counts
            and (topic is None or (d.topic_id or 0) == topic)
            and (document is None or d.id == document)
        }
        if not docs:
            raise ValueError("该范围还没有可用索引，请先更新课程索引")
        if not query.strip():
            return []
        if mode not in ("advanced", "hybrid", "keyword", "dense"):
            raise ValueError("未知检索方式")
        advanced = mode == "advanced"
        k = POOL if advanced else max(20, limit * 3)
        semantic = {}
        lexical = {}
        terms = []
        with sql(files.live, True) as db:
            if mode != "dense":
                progress("正在检索 BM25 关键词索引")
                terms = list(dict.fromkeys(tokens(query)))
                if advanced:
                    terms = [t for t in terms if t not in FILLER]
                terms = terms[:64]
                lexical = lexical_ranks(db, docs, terms, k)
            if stop and stop.is_set():
                raise Stopped()
            if mode != "keyword":
                if not summary.ready:
                    raise ValueError("向量已清空，请更新索引或使用关键词检索")
                progress("正在使用本机 BGE-M3 检索")
                encoder = self.model()
                if db.execute("SELECT digest,version FROM meta").fetchone() != (
                    encoder.digest,
                    VERSION,
                ):
                    raise ValueError("模型或分块规则已变化，请更新索引")
                vec = encoder.embed([query])[0]
                if stop and stop.is_set():
                    raise Stopped()
                with dense(files.live, files.name) as client:
                    result = client.query_points(
                        files.name,
                        query=vec,
                        limit=k,
                        with_payload=False,
                        query_filter=Filter(
                            must=[
                                FieldCondition(
                                    key="doc", match=MatchAny(any=list(docs))
                                )
                            ]
                        ),
                    )
                    semantic = {p.id: p.score for p in result.points}
                    if advanced:
                        scores = candidate_scores(
                            client, files.name, vec, semantic, lexical
                        )
                if advanced:
                    if stop and stop.is_set():
                        raise Stopped()
                    progress("正在按关键词覆盖和内容差异重排…")
                    pool = list(candidates(db, docs, semantic, lexical, scores, terms))
                    return rerank(pool, terms, limit)
            # Reciprocal rank fusion avoids mixing BM25 and cosine score scales.
            scores = {}
            for ranking in (semantic, lexical):
                for rank, pid in enumerate(ranking, 1):
                    scores[pid] = scores.get(pid, 0) + 1 / (60 + rank)
            hits = []
            for pid in sorted(scores, key=scores.get, reverse=True)[:limit]:
                doc, loc, text = db.execute(
                    "SELECT doc,loc,body FROM chunks WHERE id=?", (pid,)
                ).fetchone()
                hits.append(
                    Hit(
                        doc,
                        docs[doc].name,
                        loc,
                        text,
                        semantic.get(pid),
                        lexical.get(pid),
                    )
                )
            return hits
