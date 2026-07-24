#!/usr/bin/env python3
"""Deterministic, self-contained DMX skill controller."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import warnings
from pathlib import Path
from typing import Any

from dmx_core.json_ops import JsonPathError, apply_operations
from dmx_core.schema import SchemaRegistry
from dmx_core.validator import validate_document


ROOT = Path(__file__).resolve().parent
SKILL_DIR = ROOT.parent
CATALOG_PATH = ROOT / "data" / "tools.json"
SCHEMA_DIR = ROOT / "data" / "schemas"
TOOLS_DIR = ROOT / "tools"


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _json_argument(raw: str) -> Any:
    if raw.startswith("@"):
        return _read_json(Path(raw[1:]).expanduser().resolve())
    return json.loads(raw)


def _emit(value: Any) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def load_catalog() -> dict[str, Any]:
    catalog = _read_json(CATALOG_PATH)
    tools = catalog.get("tools")
    if not isinstance(tools, list) or len(tools) != 64:
        raise SystemExit("内置工具目录损坏：应包含 64 个工具")
    return catalog


def tool_by_id(tool_id: str) -> dict[str, Any]:
    for tool in load_catalog()["tools"]:
        if tool.get("id") == tool_id:
            return tool
    raise SystemExit(f"未知工具 ID：{tool_id}")


def _terms(text: str) -> set[str]:
    return {
        token.lower()
        for token in re.findall(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]{2,}", text)
        if len(token) >= 2
    }


def _score_tool(query: str, tool: dict[str, Any]) -> tuple[int, list[str]]:
    lowered = query.lower()
    score = 0
    reasons: list[str] = []
    for keyword in tool.get("keywords", []):
        keyword_text = str(keyword).lower()
        if keyword_text and keyword_text in lowered:
            score += 8
            reasons.append(str(keyword))
    haystack = " ".join(
        [
            str(tool.get("id", "")),
            str(tool.get("group", "")),
            str(tool.get("summary", "")),
            " ".join(str(item) for item in tool.get("keywords", [])),
            " ".join(
                " ".join(
                    str(param.get(key, ""))
                    for key in ("name", "label", "placeholder", "help")
                )
                for param in tool.get("params", [])
            ),
            str(tool.get("reference", {}).get("content", "")),
        ]
    ).lower()
    for term in _terms(query):
        if term in haystack:
            score += 2
    tool_id = str(tool.get("id", "")).lower()
    if tool_id and tool_id in lowered:
        score += 30
        reasons.append("明确工具 ID")

    csv_plot = "csv" in lowered and any(word in lowered for word in ("绘制", "绘图", "曲线", "图表", "plot"))
    batch = any(word in lowered for word in ("批量", "每个 csv", "全部 csv", "目录里的"))
    if csv_plot and tool_id == "lmh_general_plot_csv":
        score += 35 if not batch else 5
        reasons.append("单 CSV 绘图")
    if csv_plot and batch and tool_id == "lmh_general_plot_csv_v01":
        score += 45
        reasons.append("批量 CSV 绘图")
    if "格式化" in lowered and "json" in lowered and tool_id == "formatjson":
        score += 45
        reasons.append("JSON 格式化")
    return score, reasons


def search_tools(query: str, limit: int = 5) -> dict[str, Any]:
    ranked: list[tuple[int, list[str], dict[str, Any]]] = []
    for tool in load_catalog()["tools"]:
        score, reasons = _score_tool(query, tool)
        if score > 0:
            ranked.append((score, reasons, tool))
    ranked.sort(key=lambda item: (-item[0], str(item[2].get("id"))))
    matches = []
    for score, reasons, tool in ranked[:limit]:
        matches.append(
            {
                "tool_id": tool["id"],
                "score": score,
                "reason": "、".join(dict.fromkeys(reasons)) or "内置目录文本匹配",
                "summary": tool.get("summary", ""),
                "risk": tool.get("risk", "safe"),
                "params": tool.get("params", []),
            }
        )
    return {"engine": "bundled-catalog", "query": query, "matches": matches}


def build_command(tool: dict[str, Any], values: dict[str, Any]) -> dict[str, Any]:
    parts = [str(tool["invoke"])]
    positional: list[str] = []
    optional: list[str] = []
    missing: list[str] = []
    invalid: list[str] = []
    accepted = {str(param["name"]) for param in tool.get("params", [])}
    unknown = sorted(set(values) - accepted)
    if unknown:
        invalid.append("未知参数：" + "、".join(unknown))

    for param in tool.get("params", []):
        name = str(param["name"])
        raw = values.get(name)
        kind = str(param.get("type", "str"))
        if kind == "flag":
            if raw in (True, "true", "1", "on", "yes"):
                optional.append(str(param["flag"]))
            continue
        value = "" if raw is None else str(raw).strip()
        if not value:
            if param.get("required"):
                missing.append(str(param.get("label", name)))
            continue
        if any(char in value for char in ("\x00", "\r", "\n")):
            invalid.append(str(param.get("label", name)) + " 含控制字符")
            continue
        if kind == "int":
            try:
                int(value)
            except ValueError:
                invalid.append(str(param.get("label", name)) + " 应为整数")
        choices = [str(item) for item in param.get("choices", [])]
        if choices and value not in choices:
            invalid.append(str(param.get("label", name)) + " 不在允许值中")
        rendered = (
            " ".join(shlex.quote(token) for token in value.split())
            if param.get("multi")
            else shlex.quote(value)
        )
        if param.get("positional"):
            positional.append(rendered)
        else:
            flag = str(param.get("flag", ""))
            optional.append(f"{flag} {rendered}".strip())
    parts.extend(positional)
    parts.extend(optional)
    return {"command": " ".join(parts), "missing": missing, "invalid": invalid}


def _resolve_workdir(workdir: Path | str | None) -> Path:
    resolved = (
        Path(workdir).expanduser().resolve()
        if workdir is not None
        else Path.cwd().resolve()
    )
    if not resolved.is_dir():
        raise SystemExit(f"工作目录不存在或不是目录：{resolved}")
    return resolved


def _authorized(risk: str, approved: bool, request_authorized: bool) -> bool:
    if risk == "safe":
        return approved or request_authorized
    return approved


def review_tool(
    tool_id: str,
    values: dict[str, Any],
    workdir: Path | str | None = None,
) -> dict[str, Any]:
    tool = tool_by_id(tool_id)
    built = build_command(tool, values)
    blocked = bool(built["missing"] or built["invalid"])
    risk = str(tool.get("risk", "safe"))
    resolved_workdir = _resolve_workdir(workdir)
    return {
        "status": "blocked" if blocked else "ready",
        "tool_id": tool_id,
        "summary": tool.get("summary", ""),
        "risk": risk,
        "command": built["command"],
        "workdir": str(resolved_workdir),
        "missing": built["missing"],
        "invalid": built["invalid"],
        "requires_approval": risk != "safe",
        "authorization_mode": (
            "original-request-or-explicit-approval"
            if risk == "safe"
            else "separate-explicit-approval"
        ),
        "executed": False,
    }


def _tool_argv(tool: dict[str, Any], command: str) -> list[str]:
    proposed = shlex.split(command, posix=True)
    if not proposed:
        raise SystemExit("审查命令为空")
    expected = Path(str(tool.get("file") or tool.get("invoke"))).name
    if Path(proposed[0]).name != expected:
        raise SystemExit("审查命令与工具 ID 不一致")
    executable = (TOOLS_DIR / expected).resolve()
    if executable.parent != TOOLS_DIR.resolve() or not executable.is_file():
        raise SystemExit("工具文件不在 Skill 内")
    if executable.suffix == ".py":
        return [sys.executable, str(executable), *proposed[1:]]
    if not os.access(executable, os.X_OK):
        raise SystemExit("工具文件不可执行")
    return [str(executable), *proposed[1:]]


def execute_tool(
    tool_id: str,
    values: dict[str, Any],
    approved: bool,
    allow_danger: bool,
    request_authorized: bool = False,
    workdir: Path | str | None = None,
) -> dict[str, Any]:
    review = review_tool(tool_id, values, workdir)
    if review["status"] != "ready":
        return review
    tool = tool_by_id(tool_id)
    risk = str(tool.get("risk", "safe"))
    if not _authorized(risk, approved, request_authorized):
        return {**review, "status": "awaiting-approval", "authorization_missing": True}
    if risk == "danger" and not allow_danger:
        raise SystemExit("危险工具还需要 --allow-danger")
    argv = _tool_argv(tool, str(review["command"]))
    started = time.monotonic()
    completed = subprocess.run(
        argv,
        cwd=Path(str(review["workdir"])),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return {
        **review,
        "status": "completed" if completed.returncode == 0 else "failed",
        "executed": True,
        "returncode": completed.returncode,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
        "duration_seconds": round(time.monotonic() - started, 3),
        "argv": argv,
        "authorization": (
            "separate-explicit-approval"
            if approved
            else "original-request"
        ),
    }


def _validation(document: dict[str, Any]) -> dict[str, Any]:
    registry = SchemaRegistry.load_dir(SCHEMA_DIR)
    report = validate_document(document, registry)
    issue = lambda item: {"level": item.level, "path": item.path, "message": item.message}
    return {
        "ok": report.ok,
        "errors": [issue(item) for item in report.errors],
        "warnings": [issue(item) for item in report.warnings],
    }


def validate_file(path: Path) -> dict[str, Any]:
    document = _read_json(path)
    if not isinstance(document, dict):
        raise SystemExit("DMX JSON 顶层必须是对象")
    return {"file": str(path), **_validation(document)}


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def plan_json(path: Path, operations: list[dict[str, Any]], output: Path | None) -> dict[str, Any]:
    document = _read_json(path)
    if not isinstance(document, dict):
        raise SystemExit("DMX JSON 顶层必须是对象")
    try:
        proposed, diffs = apply_operations(document, operations)
    except (KeyError, TypeError, JsonPathError) as exc:
        raise SystemExit(f"JSON 修改计划无效：{exc}") from exc
    validation = _validation(proposed)
    return {
        "status": "ready" if validation["ok"] else "blocked",
        "source": str(path),
        "target": str(output or path),
        "source_digest": _digest(path),
        "diff": [
            {"op": item.op, "path": item.path, "before": item.before, "after": item.after}
            for item in diffs
        ],
        "validation": validation,
        "requires_approval": True,
        "written": False,
    }


def apply_json(
    path: Path,
    operations: list[dict[str, Any]],
    expected_digest: str,
    output: Path | None,
    approved: bool,
) -> dict[str, Any]:
    plan = plan_json(path, operations, output)
    if plan["status"] != "ready" or not approved:
        return plan
    if plan["source_digest"] != expected_digest:
        raise SystemExit("源文件在审批后发生变化，拒绝写入")
    document = _read_json(path)
    proposed, _ = apply_operations(document, operations)
    target = output or path
    if output and target.exists():
        raise SystemExit(f"输出文件已存在：{target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    backup: Path | None = None
    if target == path:
        backup = path.with_suffix(path.suffix + ".bak")
        if backup.exists():
            backup = path.with_suffix(path.suffix + f".{int(time.time())}.bak")
        shutil.copy2(path, backup)
    fd, temporary_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(proposed, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, target)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)
    return {
        **plan,
        "status": "completed",
        "written": True,
        "backup": str(backup) if backup else None,
        "target_digest": _digest(target),
    }


def verify_bundle() -> dict[str, Any]:
    catalog = load_catalog()
    expected = {str(tool.get("file", "")) for tool in catalog["tools"]}
    actual = {path.name for path in TOOLS_DIR.iterdir() if path.is_file()}
    schemas = {path.name for path in SCHEMA_DIR.glob("*.json")}
    required_schemas = {"boundary.json", "config.json", "material.json", "mmr.json", "soln_init.json"}
    valid_risks = {"safe", "caution", "danger"}
    invalid_risks = [
        str(tool.get("id"))
        for tool in catalog["tools"]
        if tool.get("risk", "safe") not in valid_risks
    ]
    duplicate_params = [
        str(tool.get("id"))
        for tool in catalog["tools"]
        if len([param.get("name") for param in tool.get("params", [])])
        != len({param.get("name") for param in tool.get("params", [])})
    ]
    if expected != actual:
        raise SystemExit(f"工具目录不一致：missing={sorted(expected-actual)} extra={sorted(actual-expected)}")
    if schemas != required_schemas:
        raise SystemExit("Schema 目录不完整")
    if invalid_risks:
        raise SystemExit("工具风险等级无效：" + "、".join(invalid_risks))
    if duplicate_params:
        raise SystemExit("工具参数名重复：" + "、".join(duplicate_params))
    python_tools = sorted(TOOLS_DIR.glob("*.py"))
    shell_tools = sorted(TOOLS_DIR.glob("*.sh"))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        for path in python_tools:
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    forbidden_terms = [
        "qw" + "en",
        "g" + "lm",
        "open" + "ai",
        "anth" + "ropic",
        "llm" + "_" + "url",
        "llm" + "_" + "model",
        "llm" + "_" + "api_key",
        "127." + "0.0.1:8000",
        "chat/" + "completions",
    ]
    forbidden = re.compile("|".join(re.escape(item) for item in forbidden_terms), re.IGNORECASE)
    checked = [
        SKILL_DIR / "SKILL.md",
        SKILL_DIR / "agents" / ("open" + "ai.yaml"),
        ROOT / "dmx_skill.py",
        CATALOG_PATH,
    ]
    leaked = [str(path) for path in checked if forbidden.search(path.read_text(encoding="utf-8"))]
    if leaked:
        raise SystemExit("发现已禁止的模型或端点配置：" + "、".join(leaked))
    return {
        "status": "ok",
        "controller": "deterministic-local",
        "tools": len(actual),
        "python_tools": len(python_tools),
        "shell_tools": len(shell_tools),
        "schemas": len(schemas),
        "risk_counts": {
            risk: sum(
                1 for tool in catalog["tools"]
                if tool.get("risk", "safe") == risk
            )
            for risk in sorted(valid_risks)
        },
        "safe_fast_path": True,
        "model_or_endpoint_config": 0,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="DMX File Workflow 本地确定性控制器")
    sub = parser.add_subparsers(dest="command", required=True)
    search = sub.add_parser("search")
    search.add_argument("query")
    search.add_argument("--limit", type=int, default=5)
    show = sub.add_parser("show")
    show.add_argument("tool_id")
    review = sub.add_parser("review")
    review.add_argument("tool_id")
    review.add_argument("--params", required=True)
    review.add_argument("--workdir")
    execute = sub.add_parser("execute")
    execute.add_argument("tool_id")
    execute.add_argument("--params", required=True)
    execute.add_argument("--workdir")
    execute.add_argument("--request-authorized", action="store_true")
    execute.add_argument("--approved", action="store_true")
    execute.add_argument("--allow-danger", action="store_true")
    validate = sub.add_parser("validate")
    validate.add_argument("file")
    plan = sub.add_parser("json-plan")
    plan.add_argument("file")
    plan.add_argument("--operations", required=True)
    plan.add_argument("--output")
    apply = sub.add_parser("json-apply")
    apply.add_argument("file")
    apply.add_argument("--operations", required=True)
    apply.add_argument("--digest", required=True)
    apply.add_argument("--output")
    apply.add_argument("--approved", action="store_true")
    sub.add_parser("verify")
    args = parser.parse_args()

    if args.command == "search":
        _emit(search_tools(args.query, args.limit))
    elif args.command == "show":
        _emit(tool_by_id(args.tool_id))
    elif args.command == "review":
        _emit(
            review_tool(
                args.tool_id,
                _json_argument(args.params),
                args.workdir,
            )
        )
    elif args.command == "execute":
        _emit(
            execute_tool(
                args.tool_id,
                _json_argument(args.params),
                args.approved,
                args.allow_danger,
                args.request_authorized,
                args.workdir,
            )
        )
    elif args.command == "validate":
        _emit(validate_file(Path(args.file).expanduser().resolve()))
    elif args.command == "json-plan":
        _emit(
            plan_json(
                Path(args.file).expanduser().resolve(),
                _json_argument(args.operations),
                Path(args.output).expanduser().resolve() if args.output else None,
            )
        )
    elif args.command == "json-apply":
        _emit(
            apply_json(
                Path(args.file).expanduser().resolve(),
                _json_argument(args.operations),
                args.digest,
                Path(args.output).expanduser().resolve() if args.output else None,
                args.approved,
            )
        )
    elif args.command == "verify":
        _emit(verify_bundle())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
