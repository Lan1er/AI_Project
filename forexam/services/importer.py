"""Process one snapshot at a time. The database is touched only after parsing succeeds."""

import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from ..ingestion.readers import READERS, read
from ..storage.documents import Duplicate


@dataclass(frozen=True)
class Result:
    name: str
    status: str
    detail: str


class Cancelled(Exception):
    pass


class ImportBatch:
    def __init__(self, library, course, topic, paths):
        self.library = library
        self.course = course
        self.topic = topic
        self.paths = [Path(path) for path in paths]
        self.stop = Event()

    def check(self):
        if self.stop.is_set():
            raise Cancelled

    def ingest(self, source, progress):
        suffix = source.suffix.lower()
        if suffix not in READERS or not source.is_file():
            raise ValueError("不支持的格式，或文件已移动")
        if source.resolve() == self.library.path.resolve():
            raise ValueError("无法导入当前资料库")
        progress("检查内容")
        with TemporaryDirectory(prefix="forexam-") as temp:
            snapshot = Path(temp) / ("input" + suffix)
            digest = hashlib.sha256()
            with source.open("rb") as src, snapshot.open("wb") as dest:
                while chunk := src.read(1024 * 1024):
                    self.check()
                    digest.update(chunk)
                    dest.write(chunk)
            if snapshot.stat().st_size == 0:
                raise ValueError("文件为空")
            fingerprint = digest.hexdigest()
            self.library.check_duplicate(self.course, fingerprint)
            progress("解析正文")
            parts = read(snapshot, progress)
            progress("保存到资料库")
            self.library.store(
                self.course,
                self.topic,
                source,
                snapshot,
                fingerprint,
                parts,
                self.check,
            )
            blank = sum(not text for _, text in parts)
            return f"{sum(len(text) for _, text in parts):,} 字" + (
                f" · {blank} 处未识别到文字" if blank else ""
            )

    def run(self, report):
        results = []
        for i, source in enumerate(self.paths):

            def progress(step, i=i, source=source):
                self.check()
                report(i, source.name, step)

            try:
                detail = self.ingest(source, progress)
                result = Result(source.name, "已导入", detail)
            except Duplicate as e:
                result = Result(source.name, "跳过", str(e))
            except Cancelled:
                break
            except Exception as e:
                logging.getLogger(__name__).exception("Import failed: %s", source.name)
                result = Result(source.name, "失败", str(e) or "解析失败，请查看日志")
            results.append(result)
        return results
