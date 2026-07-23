#!/usr/bin/env python3
"""Verify the self-contained DMX-Claude skill payload."""

from __future__ import annotations

import ast
import json
import warnings
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parent
RUNTIME_DIR = SCRIPTS_DIR / "dmx_claude"
TOOLS_DIR = SCRIPTS_DIR / "tools"
CATALOG_PATH = RUNTIME_DIR / "data" / "tools.json"
SCHEMA_DIR = RUNTIME_DIR / "data" / "schemas"


def main() -> int:
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    entries = catalog.get("tools")
    if not isinstance(entries, list) or len(entries) != 64:
        raise SystemExit(f"expected 64 catalog entries, got {len(entries or [])}")

    expected_tools = {str(entry.get("file") or "") for entry in entries}
    actual_tools = {path.name for path in TOOLS_DIR.iterdir() if path.is_file()}
    if "" in expected_tools or len(expected_tools) != 64:
        raise SystemExit("catalog contains missing or duplicate tool filenames")
    if actual_tools != expected_tools:
        missing = sorted(expected_tools - actual_tools)
        extra = sorted(actual_tools - expected_tools)
        raise SystemExit(f"tool bundle mismatch: missing={missing}, extra={extra}")

    python_tools = sorted(TOOLS_DIR.glob("*.py"))
    shell_tools = sorted(TOOLS_DIR.glob("*.sh"))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        for path in python_tools:
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    if len(python_tools) != 34 or len(shell_tools) != 30:
        raise SystemExit(
            f"expected 34 Python and 30 shell tools, got {len(python_tools)} and {len(shell_tools)}"
        )

    expected_schemas = {
        "boundary.json",
        "config.json",
        "material.json",
        "mmr.json",
        "soln_init.json",
    }
    actual_schemas = {path.name for path in SCHEMA_DIR.glob("*.json")}
    if actual_schemas != expected_schemas:
        raise SystemExit(
            f"schema bundle mismatch: expected={sorted(expected_schemas)}, "
            f"actual={sorted(actual_schemas)}"
        )

    prompt_markers = {
        RUNTIME_DIR / "intent_router.py": "高精度意图分流器",
        RUNTIME_DIR / "embedded_tools.py": "小工具编排助手",
        RUNTIME_DIR / "llm.py": "工具参数确认助手",
        RUNTIME_DIR / "_embedded_json" / "agents" / "base.py": "build_system_prompt",
        RUNTIME_DIR / "_embedded_json" / "agents" / "router.py": "配置修改路由器",
    }
    for path, marker in prompt_markers.items():
        if marker not in path.read_text(encoding="utf-8"):
            raise SystemExit(f"system prompt marker missing from {path}: {marker}")

    print(
        json.dumps(
            {
                "status": "ok",
                "tools": len(actual_tools),
                "python_tools": len(python_tools),
                "shell_tools": len(shell_tools),
                "schemas": len(actual_schemas),
                "system_prompt_sources": len(prompt_markers),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
