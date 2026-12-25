"""Practice sets, questions and attempts, owned by a course."""

import json

SCHEMA = """
CREATE TABLE practice_sets(
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
 title TEXT NOT NULL, created TEXT NOT NULL DEFAULT (datetime('now','localtime')));
ALTER TABLE questions ADD COLUMN set_id INTEGER REFERENCES practice_sets(id) ON DELETE CASCADE;
CREATE INDEX questions_by_set ON questions(set_id,id);
CREATE TABLE attempts(
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
 response TEXT NOT NULL, score INTEGER NOT NULL CHECK(score BETWEEN 0 AND 10),
 feedback TEXT NOT NULL, created TEXT NOT NULL DEFAULT (datetime('now','localtime')));
CREATE INDEX attempts_by_question ON attempts(question_id,id);
PRAGMA user_version=4;
"""


class PracticeStore:
    def save_set(self, course, title, items):
        if not items:
            raise ValueError("题目不能为空")
        with self.connect() as db:
            sid = db.execute(
                "INSERT INTO practice_sets(course_id,title) VALUES(?,?)",
                (course, title),
            ).lastrowid
            db.executemany(
                "INSERT INTO questions(course_id,set_id,content) VALUES(?,?,?)",
                [(course, sid, json.dumps(item, ensure_ascii=False)) for item in items],
            )
            return sid

    def sets(self, course):
        with self.connect() as db:
            return db.execute(
                """SELECT s.id,s.title,s.created,count(q.id) FROM practice_sets s
            JOIN questions q ON q.set_id=s.id WHERE s.course_id=? GROUP BY s.id ORDER BY s.id DESC""",
                (course,),
            ).fetchall()

    def items(self, course, sid):
        with self.connect() as db:
            return [
                (i, json.loads(raw))
                for i, raw in db.execute(
                    "SELECT id,content FROM questions WHERE course_id=? AND set_id=? ORDER BY id",
                    (course, sid),
                )
            ]

    def remove_items(self, course, sid=None, qid=None):
        with self.connect() as db:
            if qid is not None:
                db.execute(
                    "DELETE FROM questions WHERE course_id=? AND set_id=? AND id=?",
                    (course, sid, qid),
                )
                db.execute(
                    """DELETE FROM practice_sets WHERE course_id=? AND id=? AND
                  NOT EXISTS(SELECT 1 FROM questions WHERE set_id=?)""",
                    (course, sid, sid),
                )
            elif sid is not None:
                db.execute(
                    "DELETE FROM practice_sets WHERE id=? AND course_id=?",
                    (sid, course),
                )
            else:
                db.execute("DELETE FROM practice_sets WHERE course_id=?", (course,))

    def clear_practice(self, courses):
        with self.connect() as db:
            db.executemany(
                "DELETE FROM practice_sets WHERE course_id=?",
                [(cid,) for cid in courses],
            )

    def record(self, qid, response, score, feedback):
        with self.connect() as db:
            return db.execute(
                "INSERT INTO attempts(question_id,response,score,feedback) VALUES(?,?,?,?)",
                (qid, response, score, feedback),
            ).lastrowid

    def rescore(self, aid, score):
        with self.connect() as db:
            db.execute("UPDATE attempts SET score=? WHERE id=?", (score, aid))
            db.execute("DELETE FROM mastered WHERE attempt=?", (aid,))

    def attempts(self, course):
        with self.connect() as db:
            return db.execute(
                """SELECT a.id,a.created,s.title,a.score,a.response,a.feedback,q.content
                FROM attempts a JOIN questions q ON q.id=a.question_id JOIN practice_sets s ON s.id=q.set_id
                WHERE q.course_id=? ORDER BY a.id DESC""",
                (course,),
            ).fetchall()
