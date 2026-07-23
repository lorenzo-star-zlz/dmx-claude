from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class WorkspaceError(RuntimeError):
    pass


@dataclass(frozen=True)
class DocumentSnapshot:
    display_path: Path
    target_path: Path
    document: dict[str, Any]
    digest: str


class JsonWorkspace:
    """Own local JSON discovery and conflict-safe atomic writes."""

    def __init__(self, directory: str | Path | None = None, max_bytes: int = 10 * 1024 * 1024):
        self.directory = Path(directory or Path.cwd()).expanduser().resolve()
        if not self.directory.is_dir():
            raise WorkspaceError(f"工作目录不存在：{self.directory}")
        self.max_bytes = max_bytes
        self.selected_path: Path | None = None

    @staticmethod
    def _digest(raw: bytes) -> str:
        return hashlib.sha256(raw).hexdigest()

    def change_directory(self, value: str | Path) -> Path:
        raw = Path(value).expanduser()
        candidate = raw if raw.is_absolute() else self.directory / raw
        candidate = candidate.resolve()
        if not candidate.is_dir():
            raise WorkspaceError(f"目录不存在：{candidate}")
        self.directory = candidate
        self.selected_path = None
        return candidate

    def list_json_files(self) -> list[dict[str, Any]]:
        try:
            paths = [
                path for path in self.directory.iterdir()
                if path.suffix.lower() == ".json" and path.is_file()
            ]
        except OSError as exc:
            raise WorkspaceError(f"无法读取目录 {self.directory}：{exc}") from exc
        paths.sort(key=lambda path: path.name.lower())
        result = []
        for path in paths:
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if size <= self.max_bytes:
                result.append({
                    "path": str(path.absolute()),
                    "name": path.name,
                    "size": size,
                    "target": str(path.resolve()),
                    "symlink": path.is_symlink(),
                })
        return result

    def select(self, value: str | Path) -> DocumentSnapshot:
        raw = Path(value).expanduser()
        path = raw if raw.is_absolute() else self.directory / raw
        display_path = path.absolute()
        target = path.resolve()
        if target.suffix.lower() != ".json" or not target.is_file():
            raise WorkspaceError(f"文件不存在或不是 JSON：{display_path}")
        if target.stat().st_size > self.max_bytes:
            raise WorkspaceError(f"JSON 不能超过 {self.max_bytes // 1024 // 1024} MiB")
        self.selected_path = display_path
        return self.read_snapshot()

    def read_snapshot(self) -> DocumentSnapshot:
        if self.selected_path is None:
            raise WorkspaceError("尚未选择 JSON 文件")
        display_path = self.selected_path
        target = display_path.resolve()
        try:
            raw = target.read_bytes()
            document = json.loads(raw.decode("utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise WorkspaceError(f"无法读取 JSON {display_path}：{exc}") from exc
        if not isinstance(document, dict):
            raise WorkspaceError("JSON 顶层必须是对象 {...}")
        return DocumentSnapshot(display_path, target, document, self._digest(raw))

    def write_document(self, document: dict[str, Any], expected_digest: str) -> dict[str, Any]:
        snapshot = self.read_snapshot()
        if snapshot.digest != expected_digest:
            raise WorkspaceError("目标 JSON 已被其他进程修改，已阻止覆盖；请重新提出修改。")

        target = snapshot.target_path
        backup = target.with_suffix(target.suffix + ".bak")
        shutil.copy2(target, backup)
        rendered = (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        fd, temporary_name = tempfile.mkstemp(
            prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent)
        )
        temporary = Path(temporary_name)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(rendered)
                stream.flush()
                os.fsync(stream.fileno())
            shutil.copymode(target, temporary)
            os.replace(temporary, target)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        return {
            "written": True,
            "file": str(snapshot.display_path),
            "target": str(target),
            "backup": str(backup),
            "digest": self._digest(rendered),
        }
