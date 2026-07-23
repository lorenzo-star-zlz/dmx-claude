from __future__ import annotations

import json
import urllib.request
from pathlib import Path
from typing import Any

from .config import Settings
from ._embedded_json.json_ops import DiffRecord, JsonPathError, apply_operations
from ._embedded_json.orchestrator import plan_request
from ._embedded_json.schema import SchemaRegistry
from ._embedded_json.validator import ValidationReport, validate_document


def _diff(value: DiffRecord) -> dict[str, Any]:
    return {
        "op": value.op,
        "path": value.path,
        "before": value.before,
        "after": value.after,
    }


def _report(value: ValidationReport) -> dict[str, Any]:
    convert = lambda issue: {
        "level": issue.level, "path": issue.path, "message": issue.message
    }
    return {
        "errors": [convert(issue) for issue in value.errors],
        "warnings": [convert(issue) for issue in value.warnings],
    }


def _issue_key(issue: dict[str, Any]) -> tuple[str, str, str]:
    return (
        str(issue.get("level") or ""),
        str(issue.get("path") or ""),
        str(issue.get("message") or ""),
    )


def _paths_overlap(left: str, right: str) -> bool:
    """Whether one JSON path is the other path or one of its descendants."""
    if left == right:
        return True
    return (
        left.startswith(right + ".")
        or left.startswith(right + "[")
        or right.startswith(left + ".")
        or right.startswith(left + "[")
    )
class EmbeddedConfigEngine:
    """In-process DMX JSON planner; no JSON Agent service is required."""

    MODULES = ("config", "boundary", "material", "soln_init", "mmr")

    def __init__(self, settings: Settings):
        self.settings = settings
        schema_dir = Path(__file__).resolve().parent / "data" / "schemas"
        self.registry = SchemaRegistry.load_dir(schema_dir)

    def _chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.1,
        response_format: dict[str, Any] | None = None,
        **_: Any,
    ) -> str:
        payload: dict[str, Any] = {
            "model": self.settings.llm_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": 1800,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        if response_format:
            payload["response_format"] = response_format
        request = urllib.request.Request(
            self.settings.llm_url.rstrip("/") + "/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.settings.llm_api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.settings.timeout_seconds) as response:
            result = json.loads(response.read().decode("utf-8"))
        message = result["choices"][0]["message"]
        return str(message.get("content") or message.get("reasoning_content") or "").strip()

    def plan(
        self,
        text: str,
        history: list[dict[str, str]] | None,
        document: dict[str, Any],
    ) -> dict[str, Any]:
        planned = plan_request(
            text,
            self.registry,
            document=document,
            history=history,
            prompt_profile=self.settings.prompt_profile,
            router_chat_fn=self._chat,
            agent_chat_fns={module: self._chat for module in self.MODULES},
        )
        result: dict[str, Any] = {
            "tasks": planned.tasks,
            "questions": planned.questions,
            "clarifications": planned.clarifications,
            "timings": planned.timings,
            "operations": planned.operations,
            "prompt_profile": self.settings.prompt_profile,
            "diffs": [],
            "report": None,
            "document": document,
            "updated": document,
        }
        if planned.operations:
            preview = self.preview(planned.operations, document)
            result.update({
                "diffs": preview["diffs"],
                "report": preview["report"],
                "updated": preview["updated"],
            })
        return result

    def preview(
        self, operations: list[dict[str, Any]], document: dict[str, Any]
    ) -> dict[str, Any]:
        try:
            updated, diffs = apply_operations(document, operations)
        except JsonPathError as exc:
            raise ValueError(
                "修改指令无法应用到当前文档（可能路径不存在，或多条操作相互冲突）。"
                f"详情：{exc}"
            ) from exc
        before_report = _report(validate_document(document, self.registry))
        after_report = _report(validate_document(updated, self.registry))
        baseline_errors = {
            _issue_key(issue) for issue in before_report.get("errors", [])
        }
        changed_paths = [str(item.path) for item in diffs]
        blocking_errors = []
        existing_errors = []
        for issue in after_report.get("errors", []):
            path = str(issue.get("path") or "")
            is_new = _issue_key(issue) not in baseline_errors
            touches_change = any(_paths_overlap(path, changed) for changed in changed_paths)
            (blocking_errors if is_new or touches_change else existing_errors).append(issue)
        resolved_errors = [
            issue for issue in before_report.get("errors", [])
            if _issue_key(issue) not in {
                _issue_key(current) for current in after_report.get("errors", [])
            }
        ]
        report = {
            **after_report,
            "errors": blocking_errors,
            "existing_errors": existing_errors,
            "resolved_errors": resolved_errors,
        }
        return {
            "operations": operations,
            "diffs": [_diff(item) for item in diffs],
            "report": report,
            "document": document,
            "updated": updated,
        }

    def validate(self, document: dict[str, Any]) -> dict[str, Any]:
        return _report(validate_document(document, self.registry))
