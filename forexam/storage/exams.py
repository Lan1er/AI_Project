"""Timed exams reference bank questions. Grades share the practice ledger."""

import json
import random
import time
from dataclasses import dataclass

SCHEMA = """
CREATE TABLE exams(
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
 title TEXT NOT NULL, started INTEGER NOT NULL, deadline INTEGER NOT NULL,
 submitted INTEGER, CHECK(deadline>started));
CREATE UNIQUE INDEX running_course ON exams(course_id) WHERE submitted IS NULL;
CREATE TABLE exam_items(
 exam INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
 pos INTEGER NOT NULL, qid INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
 response TEXT NOT NULL DEFAULT '', marked INTEGER NOT NULL DEFAULT 0,
 attempt INTEGER UNIQUE REFERENCES attempts(id) ON DELETE SET NULL,
 PRIMARY KEY(exam,qid), UNIQUE(exam,pos));
CREATE INDEX exam_questions ON exam_items(qid);
CREATE TRIGGER empty_exam AFTER DELETE ON exam_items BEGIN
 DELETE FROM exams WHERE id=old.exam AND NOT EXISTS(SELECT 1 FROM exam_items WHERE exam=old.exam);
END;
CREATE TABLE mastered(
 qid INTEGER PRIMARY KEY REFERENCES questions(id) ON DELETE CASCADE,
 attempt INTEGER NOT NULL REFERENCES attempts(id) ON DELETE CASCADE,
 enabled INTEGER NOT NULL);
PRAGMA user_version=5;
"""


@dataclass
class ExamItem:
    qid: int
    question: dict
    response: str
    marked: bool
    score: int | None
    feedback: str


def timestamp():
    return int(time.time())


class Exams:
    def start_exam(self, course, sid, minutes, count=0, shuffle=False):
        if not 1 <= minutes <= 300 or count < 0:
            raise ValueError("考试时长或题量无效")
        self.expire()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute(
                "SELECT 1 FROM exams WHERE course_id=? AND submitted IS NULL", (course,)
            ).fetchone():
                raise ValueError("该课程还有未提交的考试")
            rows = db.execute(
                """SELECT q.id,s.title FROM questions q JOIN practice_sets s ON q.set_id=s.id
            WHERE q.course_id=? AND s.course_id=? AND (? IS NULL OR s.id=?) ORDER BY q.id""",
                (course, course, sid, sid),
            ).fetchall()
            if not rows or count > len(rows):
                raise ValueError("题库题量不足，请先导入或生成练习")
            title = rows[0][1] if sid is not None else "综合模拟"
            if count and count < len(rows):
                rows = sorted(random.sample(rows, count))
            if shuffle:
                random.shuffle(rows)
            now = timestamp()
            eid = db.execute(
                "INSERT INTO exams(course_id,title,started,deadline) VALUES(?,?,?,?)",
                (course, title, now, now + 60 * minutes),
            ).lastrowid
            db.executemany(
                "INSERT INTO exam_items(exam,pos,qid) VALUES(?,?,?)",
                [(eid, i, r[0]) for i, r in enumerate(rows)],
            )
            return eid

    def exams(self, course):
        self.expire()
        with self.connect() as db:
            return db.execute(
                """SELECT e.id,e.title,datetime(e.started,'unixepoch','localtime'),e.deadline,e.submitted,
                count(*),count(a.id),coalesce(sum(a.score),0)
                FROM exams e JOIN exam_items i ON i.exam=e.id LEFT JOIN attempts a ON a.id=i.attempt
                WHERE e.course_id=? GROUP BY e.id ORDER BY e.id DESC""",
                (course,),
            ).fetchall()

    def paper(self, eid):
        with self.connect() as db:
            return [
                ExamItem(
                    qid, json.loads(raw), response, bool(mark), score, feedback or ""
                )
                for qid, raw, response, mark, score, feedback in db.execute(
                    """
                    SELECT q.id,q.content,i.response,i.marked,a.score,a.feedback FROM exam_items i
                    JOIN questions q ON q.id=i.qid LEFT JOIN attempts a ON a.id=i.attempt
                    WHERE i.exam=? ORDER BY i.pos""",
                    (eid,),
                )
            ]

    def draft(self, eid, qid, response, marked):
        with self.connect() as db:
            return (
                db.execute(
                    """UPDATE exam_items SET response=?,marked=? WHERE exam=? AND qid=?
                    AND EXISTS(SELECT 1 FROM exams WHERE id=? AND submitted IS NULL AND deadline>?)""",
                    (response, marked, eid, qid, eid, timestamp()),
                ).rowcount
                == 1
            )

    def expire(self):
        with self.connect() as db:
            due = db.execute(
                "SELECT id FROM exams WHERE submitted IS NULL AND deadline<=?",
                (timestamp(),),
            ).fetchall()
        for (eid,) in due:
            self.submit_exam(eid)

    @staticmethod
    def _assign(db, eid, qid, score, feedback):
        row = db.execute(
            """SELECT i.response,e.submitted,i.attempt FROM exam_items i JOIN exams e ON e.id=i.exam
                    WHERE i.exam=? AND i.qid=? AND e.submitted IS NOT NULL""",
            (eid, qid),
        ).fetchone()
        if not row or not 0 <= score <= 10:
            raise ValueError("无法修改本题得分")
        response, submitted, aid = row
        if aid is None:
            aid = db.execute(
                """INSERT INTO attempts(question_id,response,score,feedback,created)
                VALUES(?,?,?,?,datetime(?,'unixepoch','localtime'))""",
                (qid, response, score, feedback, submitted),
            ).lastrowid
            db.execute(
                "UPDATE exam_items SET attempt=? WHERE exam=? AND qid=?",
                (aid, eid, qid),
            )
        else:
            db.execute(
                "UPDATE attempts SET score=?,feedback=? WHERE id=?",
                (score, feedback, aid),
            )
            db.execute("DELETE FROM mastered WHERE attempt=?", (aid,))

    def grade_exam(self, eid, qid, score, feedback):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._assign(db, eid, qid, score, feedback)

    def submit_exam(self, eid):
        from ..graphs.practice import local_score

        with self.connect() as db:
            if not db.execute(
                "UPDATE exams SET submitted=min(deadline,?) WHERE id=? AND submitted IS NULL",
                (timestamp(), eid),
            ).rowcount:
                return False
            rows = db.execute(
                """SELECT i.qid,q.content,i.response FROM exam_items i
                    JOIN questions q ON q.id=i.qid WHERE i.exam=?""",
                (eid,),
            ).fetchall()
            for qid, raw, response in rows:
                grade = (
                    local_score(json.loads(raw), response)
                    if response.strip()
                    else (0, "未作答")
                )
                if grade is not None:
                    self._assign(db, eid, qid, *grade)
            return True

    def mark_mastered(self, qid, aid, enabled):
        with self.connect() as db:
            db.execute(
                """INSERT OR REPLACE INTO mastered(qid,attempt,enabled)
                SELECT question_id,id,? FROM attempts WHERE question_id=? AND id=?""",
                (enabled, qid, aid),
            )

    def mistakes(self, course):
        self.expire()
        with self.connect() as db:
            return [
                (
                    qid,
                    json.loads(raw),
                    aid,
                    response,
                    score,
                    feedback,
                    errors,
                    bool(done),
                    title,
                )
                for qid, raw, aid, response, score, feedback, errors, done, title in db.execute(
                    """
                WITH ranked AS (
                  SELECT a.*,row_number() OVER(PARTITION BY question_id ORDER BY created DESC,a.id DESC) rn,
                    sum(score<10) OVER(PARTITION BY question_id) errors
                  FROM attempts a JOIN questions q ON q.id=a.question_id WHERE q.course_id=?)
                SELECT q.id,q.content,r.id,r.response,r.score,r.feedback,r.errors,
                       CASE WHEN m.attempt=r.id THEN m.enabled ELSE r.score=10 END,s.title
                FROM ranked r JOIN questions q ON q.id=r.question_id JOIN practice_sets s ON s.id=q.set_id
                LEFT JOIN mastered m ON m.qid=q.id WHERE r.rn=1 AND r.errors>0 ORDER BY r.created DESC,r.id DESC""",
                    (course,),
                )
            ]

    def activity(self, course, days=0):
        self.expire()
        with self.connect() as db:
            return db.execute(
                """SELECT date(a.created),q.id,json_extract(q.content,'$.kind'),a.score,i.exam
                FROM attempts a JOIN questions q ON a.question_id=q.id LEFT JOIN exam_items i ON i.attempt=a.id
                WHERE q.course_id=? AND (?=0 OR date(a.created)>=date('now','localtime',?))
                ORDER BY a.created,a.id""",
                (course, days, f"-{max(days - 1, 0)} days"),
            ).fetchall()
