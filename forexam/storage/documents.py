"""Course, topic and document operations on a Library connection."""

import sqlite3
from dataclasses import dataclass

UPGRADE = """
ALTER TABLE courses ADD COLUMN semester TEXT NOT NULL DEFAULT '';
ALTER TABLE documents ADD COLUMN digest TEXT;
ALTER TABLE documents ADD COLUMN size INTEGER NOT NULL DEFAULT 0;
ALTER TABLE documents ADD COLUMN added TEXT;
ALTER TABLE documents ADD COLUMN pieces INTEGER NOT NULL DEFAULT 0;
ALTER TABLE documents ADD COLUMN chars INTEGER NOT NULL DEFAULT 0;
CREATE UNIQUE INDEX course_digest ON documents(course_id, digest);
CREATE TABLE originals(
 document_id INTEGER PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
 content BLOB NOT NULL);
CREATE TABLE sections(
 document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
 position INTEGER NOT NULL, location TEXT NOT NULL, text TEXT NOT NULL,
 PRIMARY KEY(document_id, position));
PRAGMA user_version=2;
"""


@dataclass(frozen=True)
class Document:
    id: int
    name: str
    topic_id: int | None
    size: int
    added: str
    pieces: int
    chars: int


class Duplicate(ValueError):
    pass


def clean(name):
    if not 1 <= len(name.strip()) <= 60:
        raise ValueError("名称需为 1 至 60 个字符")
    return name.strip()


class Documents:
    def catalogue(self):
        with self.connect() as db:
            return db.execute(
                "SELECT id,name,semester FROM courses ORDER BY id DESC"
            ).fetchall()

    def topics(self, course):
        with self.connect() as db:
            return db.execute(
                "SELECT id,name FROM topics WHERE course_id=? ORDER BY id", (course,)
            ).fetchall()

    def edit_course(self, course, name, semester):
        with self.connect() as db:
            try:
                db.execute(
                    "UPDATE courses SET name=?,semester=? WHERE id=?",
                    (clean(name), semester.strip(), course),
                )
            except sqlite3.IntegrityError:
                raise ValueError("已有同名课程") from None

    def edit_topic(self, course, name, topic=None):
        with self.connect() as db:
            try:
                if topic is None:
                    return db.execute(
                        "INSERT INTO topics(course_id,name) VALUES(?,?)",
                        (course, clean(name)),
                    ).lastrowid
                db.execute(
                    "UPDATE topics SET name=? WHERE course_id=? AND id=?",
                    (clean(name), course, topic),
                )
                return topic
            except sqlite3.IntegrityError:
                raise ValueError("该课程已有同名主题") from None

    def remove_course(self, course):
        from ..retrieval.index import CourseIndex

        CourseIndex(self, course).clear()
        with self.connect() as db:
            db.execute("DELETE FROM courses WHERE id=?", (course,))

    def remove_topic(self, course, topic):
        with self.connect() as db:
            db.execute("DELETE FROM topics WHERE course_id=? AND id=?", (course, topic))

    def remove_document(self, course, doc):
        from ..retrieval.index import CourseIndex

        CourseIndex(self, course).discard(doc)
        with self.connect() as db:
            db.execute(
                "DELETE FROM documents WHERE course_id=? AND id=?", (course, doc)
            )

    @staticmethod
    def _check_topic(db, course, topic):
        if (
            topic is not None
            and not db.execute(
                "SELECT 1 FROM topics WHERE id=? AND course_id=?", (topic, course)
            ).fetchone()
        ):
            raise ValueError("主题不属于当前课程")

    def move(self, course, doc, topic):
        with self.connect() as db:
            self._check_topic(db, course, topic)
            db.execute(
                "UPDATE documents SET topic_id=? WHERE id=? AND course_id=?",
                (topic, doc, course),
            )

    def documents(self, course):
        with self.connect() as db:
            rows = db.execute(
                """SELECT d.id,d.name,d.topic_id,d.size,coalesce(date(d.added,'localtime'),''),
            d.pieces,d.chars FROM documents d
            WHERE d.course_id=? ORDER BY d.id DESC""",
                (course,),
            )
            return [Document(*r) for r in rows]

    def sections(self, doc):
        with self.connect() as db:
            return db.execute(
                "SELECT location,text FROM sections WHERE document_id=? ORDER BY position",
                (doc,),
            ).fetchall()

    def check_duplicate(self, course, digest):
        with self.connect() as db:
            match = db.execute(
                """SELECT d.name,coalesce(t.name,'未分类') FROM documents d LEFT JOIN topics t ON d.topic_id=t.id
            WHERE d.course_id=? AND d.digest=?""",
                (course, digest),
            ).fetchone()
            if match:
                raise Duplicate(f"与「{match[1]}」中的 {match[0]} 内容相同")

    def store(self, course, topic, source, snapshot, digest, parts, check):
        size = snapshot.stat().st_size
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._check_topic(db, course, topic)
            doc = db.execute(
                """INSERT INTO documents(course_id,topic_id,name,source_path,digest,size,added,pieces,chars)
            VALUES(?,?,?,?,?,?,CURRENT_TIMESTAMP,?,?)""",
                (
                    course,
                    topic,
                    source.name,
                    str(source),
                    digest,
                    size,
                    len(parts),
                    sum(len(t) for _, t in parts),
                ),
            ).lastrowid
            db.execute("INSERT INTO originals VALUES(?,zeroblob(?))", (doc, size))
            with (
                snapshot.open("rb") as stream,
                db.blobopen("originals", "content", doc) as blob,
            ):
                while block := stream.read(1024 * 1024):
                    check()
                    blob.write(block)
            db.executemany(
                "INSERT INTO sections VALUES(?,?,?,?)",
                ((doc, i, loc, text) for i, (loc, text) in enumerate(parts)),
            )
            check()
            return doc
