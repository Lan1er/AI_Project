"""Scope each conversation to one course, topic and answering policy."""

import json
from dataclasses import asdict, dataclass, field

CHAT_SCHEMA = """
ALTER TABLE conversations ADD COLUMN mode TEXT NOT NULL DEFAULT 'strict';
ALTER TABLE conversations ADD COLUMN scope INTEGER NOT NULL DEFAULT -1;
CREATE TABLE turns(
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
 question TEXT NOT NULL, answer TEXT NOT NULL, metadata TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX turns_by_chat ON turns(conversation_id,id);
CREATE TRIGGER chat_topic_removed AFTER DELETE ON topics
BEGIN
 UPDATE conversations SET scope=0 WHERE course_id=old.course_id AND scope=old.id;
END;
PRAGMA user_version=3;
"""


@dataclass(frozen=True)
class Scope:
    course: int | None
    topic: int | None
    mode: str

    def params(self):
        return (self.course, -1 if self.topic is None else self.topic, self.mode)


@dataclass
class Turn:
    question: str
    answer: str
    refs: list
    query: str = ""
    model: str = ""
    elapsed: float = 0
    tokens: int | None = None
    grounded: bool = True
    notice: str = ""
    trace: list[str] = field(default_factory=list)


class Chats:
    def chats(self, scope):
        with self.connect() as db:
            return db.execute(
                """SELECT c.id,c.title FROM conversations c
                LEFT JOIN turns t ON c.id=t.conversation_id
                WHERE c.course_id IS ? AND c.scope=? AND c.mode=?
                GROUP BY c.id ORDER BY max(t.id) DESC,c.id DESC""",
                scope.params(),
            ).fetchall()

    def transcript(self, cid):
        if cid is None:
            return []
        with self.connect() as db:
            return [
                Turn(question, answer, **json.loads(meta))
                for question, answer, meta in db.execute(
                    "SELECT question,answer,metadata FROM turns WHERE conversation_id=? ORDER BY id",
                    (cid,),
                )
            ]

    def save_turn(self, scope, cid, turn, replace_last=False):
        with self.connect() as db:
            if cid is None:
                title = " ".join(turn.question.split())[:40]
                cid = db.execute(
                    "INSERT INTO conversations(course_id,scope,mode,title) VALUES(?,?,?,?)",
                    (*scope.params(), title),
                ).lastrowid
            elif not db.execute(
                "SELECT 1 FROM conversations WHERE course_id IS ? AND scope=? AND mode=? AND id=?",
                (*scope.params(), cid),
            ).fetchone():
                raise ValueError("对话与当前资料范围不符，请新建对话")
            if replace_last:
                db.execute(
                    "DELETE FROM turns WHERE id=(SELECT max(id) FROM turns WHERE conversation_id=?)",
                    (cid,),
                )
            info = asdict(turn)
            question = info.pop("question")
            answer = info.pop("answer")
            db.execute(
                "INSERT INTO turns(conversation_id,question,answer,metadata) VALUES(?,?,?,?)",
                (cid, question, answer, json.dumps(info, ensure_ascii=False)),
            )
            return cid

    def delete_chat(self, cid):
        with self.connect() as db:
            db.execute("DELETE FROM conversations WHERE id=?", (cid,))
