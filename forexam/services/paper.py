"""Local, editable exam extraction. No network calls."""

import re
import string

from pydantic import BaseModel, Field, ValidationError

TYPES = (
    "单选题",
    "多选题",
    "判断题",
    "填空题",
    "简答题",
    "计算题",
    "论述题",
    "名词解释",
    "综合题",
    "程序设计题",
    "证明题",
)
LETTERS = string.ascii_uppercase[:10]
ALIASES = {
    "单项选择题": "单选题",
    "多项选择题": "多选题",
    "单项选择": "单选题",
    "多项选择": "多选题",
    "single choice": "单选题",
    "multiple choice": "选择题",
    "true or false": "判断题",
    "true/false": "判断题",
    "short answer": "简答题",
    "fill in the blanks": "填空题",
}
HEADER = re.compile(
    r"^(?:(?:第?[一二三四五六七八九十\d]+[、.．部分章节：:\s]+)|(?:part|section)\s+\w+[.:\s]+)?("
    + "|".join([*ALIASES, *TYPES])
    + r"|[\u4e00-\u9fff]{1,9}题)(?=$|[\s（(:：共])",
    re.IGNORECASE,
)
NUMBER = re.compile(
    r"^(?:第\s*\d+\s*题[.、:：]?|(?:Q(?:uestion)?\s*)?\d+[、.．)）:：](?!\d)|[（(]\d+[）)])\s*",
    re.IGNORECASE,
)
OPTION = re.compile(r"(?:^|\s)[(（]?([A-J])[.．、)）:：]\s*", re.MULTILINE)


class Question(BaseModel):
    kind: str = Field(min_length=1, max_length=30)
    stem: str = Field(min_length=1, max_length=6000)
    options: list[str] = Field(default_factory=list, max_length=10)
    answer: str = ""
    explanation: str = ""
    source: int = Field(default=0, ge=0)
    concept: str = ""


def letters(value):
    return "".join(sorted(re.sub(r"[\s,，、;；]+", "", value.upper())))


def validate(item, required=True):
    try:
        q = Question.model_validate(item)
    except ValidationError:
        raise ValueError("题目字段不完整，请核对题型、题干、选项和答案。") from None
    q.kind = q.kind.strip()
    q.stem = q.stem.strip()
    q.answer = q.answer.strip()
    if (
        not q.kind
        or not q.stem
        or (required and (not q.answer or not q.explanation.strip()))
    ):
        raise ValueError("缺少题型、题干、参考答案或解析")
    if q.kind == "判断题":
        q.options = ["正确", "错误"]
        q.answer = {
            "正确": "A",
            "对": "A",
            "√": "A",
            "true": "A",
            "错误": "B",
            "错": "B",
            "×": "B",
            "false": "B",
        }.get(q.answer.lower(), q.answer)
    if (q.kind in TYPES[:2] or q.kind == "选择题") and len(q.options) < 2:
        raise ValueError("选择题至少需要两个选项")
    if q.kind in TYPES[3:] and q.options:
        raise ValueError("该题型不应带选择题选项")
    if q.options:
        q.options = [s.strip() for s in q.options]
        if (
            len(q.options) < 2
            or not all(q.options)
            or len(set(q.options)) != len(q.options)
        ):
            raise ValueError("选项重复、为空或数量不足")
        if q.answer:
            a = letters(q.answer)
            if (
                not a
                or len(set(a)) != len(a)
                or not set(a) <= set(LETTERS[: len(q.options)])
            ):
                raise ValueError("选择题答案须为有效选项字母")
            if (q.kind in ("单选题", "判断题") and len(a) != 1) or (
                q.kind == "多选题" and len(a) < 2
            ):
                raise ValueError("答案数量与题型不匹配")
            q.answer = a
    return q.model_dump()


def parse_block(kind, body):
    parts = re.split(
        r"(?:^|\s)(?:参考答案|答案|Answer)\s*[:：]\s*",
        body,
        maxsplit=1,
        flags=re.IGNORECASE,
    )
    solution = (
        re.split(
            r"(?:^|\s)(?:解析|Explanation)\s*[:：]\s*",
            parts[1],
            maxsplit=1,
            flags=re.IGNORECASE,
        )
        if len(parts) > 1
        else []
    )
    choices = list(OPTION.finditer(parts[0]))
    opts = []
    stem = parts[0].strip()
    if len(choices) >= 2 and "".join(m[1] for m in choices) == LETTERS[: len(choices)]:
        stem = parts[0][: choices[0].start()].strip()
        opts = [
            parts[0][
                m.end() : choices[i + 1].start() if i + 1 < len(choices) else None
            ].strip()
            for i, m in enumerate(choices)
        ]
    return {
        "kind": kind or ("选择题" if opts else "待确认"),
        "stem": stem,
        "options": opts,
        "answer": solution[0].strip() if solution else "",
        "explanation": solution[1].strip() if len(solution) > 1 else "",
    }


def parse_paper(text):
    rows = []
    kind = ""
    block = []

    def flush():
        if block:
            rows.append(parse_block(kind, "\n".join(block)))
            block.clear()

    for line in text.splitlines():
        line = line.strip().lstrip("#").strip()
        if not line:
            continue
        if re.match(r"^(参考答案|答案汇总|答案与解析)\s*$", line):
            break
        heading = HEADER.match(line)
        if heading:
            flush()
            kind = ALIASES.get(heading[1].lower(), heading[1])
        elif NUMBER.match(line):
            flush()
            block.append(NUMBER.sub("", line))
        elif block or kind and not re.match(r"^(共|每题|本题|每小题)", line):
            block.append(line)
    flush()
    return rows or [parse_block("", text)]


def plan(text):
    kinds = []
    for line in text.splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r"(.{1,30}?)\s+(\d{1,3})", line.strip())
        if not match or not int(match[2]) or match[1] == "待确认":
            raise ValueError(
                "每行填写题型、空格和正整数，例如 单选题 5。请修正待确认题型。"
            )
        kinds.extend([match[1]] * int(match[2]))
    if not 1 <= len(kinds) <= 100:
        raise ValueError("每组支持 1 至 100 题")
    return kinds
