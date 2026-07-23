from __future__ import annotations

import os
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DEFAULT_TOOL_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent / "tools")


@dataclass(frozen=True)
class Settings:
    """Portable runtime configuration for APIs and the local tool executor."""

    llm_url: str = "http://127.0.0.1:8000/v1"
    llm_model: str = "Qwen/Qwen3.6-35B-A3B"
    llm_api_key: str = "EMPTY"
    prompt_profile: str = "base"
    timeout_seconds: float = 60.0
    tool_scripts_dir: str = DEFAULT_TOOL_SCRIPTS_DIR
    tool_timeout_seconds: float = 3600.0
    allow_danger_tools: bool = False

    @staticmethod
    def _config_file() -> Path | None:
        explicit = os.getenv("DMX_CLAUDE_CONFIG")
        candidates = [Path(explicit).expanduser()] if explicit else [
            Path.cwd() / "dmx-claude.json",
            Path.home() / ".config" / "dmx-claude" / "config.json",
        ]
        return next((path for path in candidates if path.is_file()), None)

    @classmethod
    def _file_values(cls) -> dict[str, Any]:
        path = cls._config_file()
        if path is None:
            return {}
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            raise ValueError(f"DMX-Claude config must be a JSON object: {path}")
        return value

    @staticmethod
    def _bool(value: Any) -> bool:
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in {"1", "true", "yes", "on"}

    @classmethod
    def from_env(cls) -> "Settings":
        file_values = cls._file_values()

        def configured(env_name: str, key: str, default: Any) -> Any:
            return os.getenv(env_name, file_values.get(key, default))

        return cls(
            llm_url=str(configured("DMX_LLM_URL", "llm_url", cls.llm_url)).rstrip("/"),
            llm_model=str(configured("DMX_LLM_MODEL", "llm_model", cls.llm_model)),
            llm_api_key=str(configured("DMX_LLM_API_KEY", "llm_api_key", cls.llm_api_key)),
            prompt_profile=str(configured(
                "DMX_PROMPT_PROFILE", "prompt_profile", cls.prompt_profile
            )).strip().lower(),
            timeout_seconds=float(configured("DMX_CLAUDE_TIMEOUT", "timeout_seconds", cls.timeout_seconds)),
            tool_scripts_dir=str(configured("DMX_TOOL_SCRIPTS_DIR", "tool_scripts_dir", cls.tool_scripts_dir)),
            tool_timeout_seconds=float(configured(
                "DMX_TOOL_TIMEOUT", "tool_timeout_seconds", cls.tool_timeout_seconds
            )),
            allow_danger_tools=cls._bool(configured(
                "DMX_ALLOW_DANGER_TOOLS", "allow_danger_tools", cls.allow_danger_tools
            )),
        )
