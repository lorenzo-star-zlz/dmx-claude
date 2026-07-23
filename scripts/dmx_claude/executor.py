from __future__ import annotations

import os
import shlex
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, TextIO

from .config import Settings


class ToolExecutionError(RuntimeError):
    """Raised when a proposed command is not safe to execute locally."""


OutputCallback = Callable[[str, str], None]


class LocalToolExecutor:
    """Execute one reviewed catalog tool without invoking a shell.

    The command supplied by smalltools is treated only as an argv template. The
    executable is replaced with a file resolved inside ``tool_scripts_dir`` and
    must match the selected catalog entry. This prevents command substitution,
    pipes, redirects, and arbitrary executables from reaching a shell.
    """

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or Settings.from_env()

    @staticmethod
    def _expected_names(tool: dict[str, Any]) -> set[str]:
        names: set[str] = set()
        for key in ("file", "invoke", "path"):
            value = str(tool.get(key) or "").strip()
            if value:
                names.add(Path(value).name)
        return names

    def _argv(self, tool: dict[str, Any], built: dict[str, Any]) -> list[str]:
        command = str(built.get("command") or "").strip()
        if not command:
            raise ToolExecutionError("smalltools did not return an executable command")
        try:
            proposed = shlex.split(command, posix=True)
        except ValueError as exc:
            raise ToolExecutionError(f"invalid reviewed command: {exc}") from exc
        if not proposed:
            raise ToolExecutionError("reviewed command is empty")

        expected = self._expected_names(tool)
        proposed_name = Path(proposed[0]).name
        if not expected or proposed_name not in expected:
            raise ToolExecutionError(
                f"reviewed executable {proposed_name!r} does not match selected tool"
            )

        scripts_dir = Path(self.settings.tool_scripts_dir).expanduser().resolve()
        executable = (scripts_dir / proposed_name).resolve()
        if executable.parent != scripts_dir:
            raise ToolExecutionError("tool executable escaped the configured scripts directory")
        if not executable.is_file():
            raise ToolExecutionError(f"tool executable not found: {executable}")

        prefix = [str(executable)]
        if executable.suffix == ".py" and (os.name == "nt" or not os.access(executable, os.X_OK)):
            prefix = [sys.executable, str(executable)]
        elif not os.access(executable, os.X_OK):
            raise ToolExecutionError(f"tool is not executable: {executable}")
        return prefix + proposed[1:]

    @staticmethod
    def _drain(stream: TextIO, name: str, callback: OutputCallback, sink: list[str]) -> None:
        try:
            for line in iter(stream.readline, ""):
                sink.append(line)
                callback(name, line)
        finally:
            stream.close()

    def execute(
        self,
        tool: dict[str, Any],
        built: dict[str, Any],
        callback: OutputCallback | None = None,
    ) -> dict[str, Any]:
        risk = str(built.get("risk") or tool.get("risk") or "unknown").lower()
        if risk == "danger" and not self.settings.allow_danger_tools:
            raise ToolExecutionError(
                "danger tool execution is disabled; set DMX_ALLOW_DANGER_TOOLS=true to enable it"
            )

        argv = self._argv(tool, built)
        emit = callback or (lambda _stream, _line: None)
        started = time.monotonic()
        try:
            process = subprocess.Popen(
                argv,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
        except OSError as exc:
            raise ToolExecutionError(f"failed to start tool: {exc}") from exc

        stdout: list[str] = []
        stderr: list[str] = []
        assert process.stdout is not None and process.stderr is not None
        threads = [
            threading.Thread(target=self._drain, args=(process.stdout, "stdout", emit, stdout), daemon=True),
            threading.Thread(target=self._drain, args=(process.stderr, "stderr", emit, stderr), daemon=True),
        ]
        for thread in threads:
            thread.start()
        try:
            return_code = process.wait(timeout=self.settings.tool_timeout_seconds)
        except subprocess.TimeoutExpired as exc:
            process.kill()
            process.wait()
            for thread in threads:
                thread.join(timeout=2)
            raise ToolExecutionError(
                f"tool timed out after {self.settings.tool_timeout_seconds:g} seconds"
            ) from exc
        for thread in threads:
            thread.join(timeout=2)

        return {
            "executed": True,
            "returncode": return_code,
            "stdout": "".join(stdout),
            "stderr": "".join(stderr),
            "duration_seconds": round(time.monotonic() - started, 3),
            "argv": argv,
        }
