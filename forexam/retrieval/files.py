"""One owned directory per course. Publish a complete build via same-disk renames."""

import os
import shutil
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

SQL = "passages.sqlite3"
MARKER = ".forexam-index"
VECTOR = "vectors"


def size(path):
    if not path.is_dir():
        return 0
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def link(p):
    return p.is_symlink() or p.is_junction()


@dataclass(frozen=True)
class Files:
    root: Path
    course: int

    @property
    def name(self):
        return f"course_{int(self.course)}"

    @property
    def directory(self):
        return self.root / "forexam-indexes" / self.name

    @property
    def live(self):
        return self.directory / "current"

    @property
    def vector_file(self):
        return self.live / VECTOR / "collection" / self.name / "storage.sqlite"

    def check(self):
        for directory in (self.directory.parent, self.directory):
            if link(directory):
                raise ValueError("索引目录包含链接，已停止操作")
        if not self.directory.exists():
            return
        marker = self.directory / MARKER
        if link(marker) or not marker.is_file() or marker.read_text() != self.name:
            raise ValueError("无法确认索引目录归属，已停止操作")
        # Never recursively clear user-created files in a selected library.
        db = f"{VECTOR}/collection/{self.name}/storage.sqlite"
        allowed = {
            SQL,
            VECTOR,
            f"{VECTOR}/.lock",
            f"{VECTOR}/meta.json",
            f"{VECTOR}/collection",
            f"{VECTOR}/collection/{self.name}",
            db,
        }
        for file in (SQL, db):
            allowed.update(file + suffix for suffix in ("-journal", "-wal", "-shm"))
        for folder in self.directory.iterdir():
            if folder == marker:
                continue
            if (
                folder.name not in ("current", "building", "previous")
                or link(folder)
                or not folder.is_dir()
            ):
                raise ValueError("索引目录含有其他文件，请先移出")
            for base, dirs, files in os.walk(folder, followlinks=False):
                for child in dirs + files:
                    path = Path(base) / child
                    if link(path) or path.relative_to(folder).as_posix() not in allowed:
                        raise ValueError(f"索引内发现未知文件，已停止操作：{path.name}")

    def recover(self):
        self.check()
        previous = self.directory / "previous"
        if previous.exists():
            if not self.live.exists():
                previous.rename(self.live)
            else:
                shutil.rmtree(previous)
        building = self.directory / "building"
        if building.exists():
            shutil.rmtree(building)

    @contextmanager
    def stage(self, copy):
        self.recover()
        if not self.directory.exists():
            self.directory.mkdir(parents=True)
            (self.directory / MARKER).write_text(self.name)
        stage = self.directory / "building"
        previous = self.directory / "previous"
        try:
            if copy and self.live.exists():
                shutil.copytree(self.live, stage)
            else:
                stage.mkdir()
            yield stage
            self.check()
            if self.live.exists():
                self.live.rename(previous)
            stage.rename(self.live)
        finally:
            self.recover()

    def clear(self, vectors_only=False):
        self.recover()
        if not self.directory.exists():
            return 0
        before = size(self.live)
        if vectors_only:
            folder = self.live / VECTOR
            if folder.exists():
                shutil.rmtree(folder)
        else:
            if self.live.exists():
                shutil.rmtree(self.live)
            (self.directory / MARKER).unlink()
            self.directory.rmdir()
        return before - size(self.live)
