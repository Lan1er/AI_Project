import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from .chats import CHAT_SCHEMA, Chats
from .documents import UPGRADE, Documents
from .exams import SCHEMA as EXAM_SCHEMA
from .exams import Exams
from .practice import SCHEMA as PRACTICE_SCHEMA
from .practice import PracticeStore

DDL = """
CREATE TABLE IF NOT EXISTS courses(
 id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS topics(
 id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
 name TEXT NOT NULL, UNIQUE(course_id,name));
CREATE TABLE IF NOT EXISTS documents(
 id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
 topic_id INTEGER REFERENCES topics(id) ON DELETE SET NULL,
 name TEXT NOT NULL, source_path TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS conversations(
 id INTEGER PRIMARY KEY, course_id INTEGER REFERENCES courses(id) ON DELETE CASCADE,
 title TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS questions(
 id INTEGER PRIMARY KEY, course_id INTEGER REFERENCES courses(id) ON DELETE CASCADE,
 content TEXT NOT NULL);
PRAGMA user_version=1;
"""


class Library(Documents, Chats, PracticeStore, Exams):
    def __init__(self, directory):
        root = Path(directory)
        root.mkdir(exist_ok=True, parents=True)
        self.path = root / "forexam.sqlite3"
        with self.connect() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                if db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table'"
                ).fetchone():
                    raise ValueError("目录中存在其他数据库，请选择空目录")
                db.executescript("BEGIN;" + DDL + "COMMIT;")
            elif version not in (1, 2, 3, 4, 5):
                raise ValueError("数据库版本不兼容")
            db.execute("SELECT id,name,created_at FROM courses LIMIT 0")
            for table in ("documents", "topics", "conversations", "questions"):
                db.execute(f"SELECT course_id FROM {table} LIMIT 0")
            if version < 2:
                db.executescript("BEGIN IMMEDIATE;" + UPGRADE + "COMMIT;")
            db.execute("SELECT semester FROM courses LIMIT 0")
            db.execute("SELECT digest FROM documents LIMIT 0")
            if version < 3:
                db.executescript("BEGIN IMMEDIATE;" + CHAT_SCHEMA + "COMMIT;")
            if version < 4:
                db.executescript("BEGIN IMMEDIATE;" + PRACTICE_SCHEMA + "COMMIT;")
            if version < 5:
                db.executescript("BEGIN IMMEDIATE;" + EXAM_SCHEMA + "COMMIT;")
        self.expire()

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path, timeout=1)) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            yield db

    def create(self, name):
        name = name.strip()
        if not 1 <= len(name) <= 60:
            raise ValueError("课程名称需为 1 至 60 个字符")
        with self.connect() as db:
            try:
                return db.execute(
                    "INSERT INTO courses(name) VALUES(?)", (name,)
                ).lastrowid
            except sqlite3.IntegrityError:
                raise ValueError("已有同名课程") from None

    def courses(self):
        with self.connect() as db:
            return db.execute("""SELECT name, date(created_at,'localtime'),
            (SELECT count(*) FROM documents WHERE course_id=c.id)
            FROM courses c ORDER BY id DESC""").fetchall()
