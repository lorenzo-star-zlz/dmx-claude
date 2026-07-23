from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from typing import Any

from .client import DMXServiceClient
from .router import Intent, classify, strip_prefix


@dataclass
class PendingChange:
    token: str
    request: str
    operations: list[dict[str, Any]]
    document: dict[str, Any] | None
    created_at: float


class DMXClaude:
    """A bounded agent workflow: understand, call domain tools, gate mutations."""

    def __init__(self, client: DMXServiceClient | None = None, confirmation_ttl: int = 900):
        self.client = client or DMXServiceClient()
        self.confirmation_ttl = confirmation_ttl
        self._pending: dict[str, PendingChange] = {}

    @staticmethod
    def _token(
        request: str,
        operations: list[dict[str, Any]],
        document: dict[str, Any] | None = None,
    ) -> str:
        canonical = json.dumps(
            {"request": request, "operations": operations, "document": document},
            ensure_ascii=False, sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]

    @staticmethod
    def _compact_plan(plan: dict[str, Any]) -> dict[str, Any]:
        """Keep decision evidence while omitting full before/after documents."""
        keys = (
            "tasks", "questions", "clarifications", "timings", "operations",
            "prompt_profile", "diffs", "report",
        )
        return {key: plan[key] for key in keys if key in plan}

    def ask(
        self,
        text: str,
        history: list[dict[str, str]] | None = None,
        document: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        request = strip_prefix(text)
        intent = classify(text)
        if intent is Intent.STATUS:
            return {"status": "complete", "intent": intent.value, "result": self.client.status()}
        if intent is Intent.CONFIG:
            return self._plan_config(request, history, document)
        if intent is Intent.TOOL:
            return {"status": "complete", "intent": intent.value, "result": self.client.find_tools(request)}
        if intent is Intent.MIXED:
            return {
                "status": "split",
                "intent": intent.value,
                "config": self._plan_config(request, history, document),
                "tools": self.client.find_tools(request),
            }
        return {
            "status": "needs_direction",
            "intent": intent.value,
            "message": "请用 /config 描述配置修改，或用 /tool 描述要找的脚本工具。",
        }

    def _plan_config(
        self,
        request: str,
        history: list[dict[str, str]] | None,
        document: dict[str, Any] | None,
    ) -> dict[str, Any]:
        plan = self.client.plan_config(request, history, document)
        compact_plan = self._compact_plan(plan)
        questions = plan.get("questions") or []
        clarifications = plan.get("clarifications") or []
        operations = plan.get("operations") or []
        if questions or clarifications:
            return {
                "status": "needs_clarification",
                "intent": Intent.CONFIG.value,
                "questions": questions,
                "clarifications": clarifications,
                "plan": compact_plan,
            }
        if not operations:
            return {"status": "no_change", "intent": Intent.CONFIG.value, "plan": compact_plan}
        token = self._token(request, operations, document)
        self._pending[token] = PendingChange(token, request, operations, document, time.time())
        return {
            "status": "awaiting_confirmation",
            "intent": Intent.CONFIG.value,
            "confirmation_token": token,
            "message": f"检查 diff 和校验报告后，调用 confirm('{token}') 才会写入。",
            "plan": compact_plan,
        }

    def confirm(
        self,
        token: str,
        current_document: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        pending = self._pending.get(token)
        if pending is None:
            return {"status": "rejected", "reason": "unknown_confirmation_token"}
        if time.time() - pending.created_at > self.confirmation_ttl:
            self._pending.pop(token, None)
            return {"status": "rejected", "reason": "expired_confirmation_token"}
        # Re-preview against the caller's latest document for stateless local
        # files, or the server's active document for the legacy web workflow.
        preview = self.client.preview_config(pending.operations, current_document)
        errors = ((preview.get("report") or {}).get("errors") or [])
        if errors:
            return {"status": "blocked", "reason": "validation_failed", "preview": preview}
        if current_document is not None:
            self._pending.pop(token, None)
            return {
                "status": "complete",
                "result": {
                    "written": False,
                    "updated": preview.get("updated"),
                    "diffs": preview.get("diffs") or [],
                    "report": preview.get("report"),
                },
            }
        result = self.client.apply_config(pending.operations)
        if result.get("written"):
            self._pending.pop(token, None)
            return {"status": "complete", "result": result}
        return {"status": "blocked", "reason": "server_refused_write", "result": result}

    def stage_operations(
        self,
        request: str,
        operations: list[dict[str, Any]],
        document: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Stage deterministic operations selected from server clarification choices."""
        if not operations:
            return {"status": "no_change", "intent": Intent.CONFIG.value}
        preview = self.client.preview_config(operations, document)
        errors = ((preview.get("report") or {}).get("errors") or [])
        if errors:
            return {"status": "blocked", "reason": "validation_failed", "preview": preview}
        token = self._token(request, operations, document)
        self._pending[token] = PendingChange(token, request, operations, document, time.time())
        return {
            "status": "awaiting_confirmation",
            "intent": Intent.CONFIG.value,
            "confirmation_token": token,
            "plan": {
                "operations": operations,
                "diffs": preview.get("diffs") or [],
                "report": preview.get("report"),
            },
        }

    def prepare_command(self, query: str, tool_id: str, params: dict[str, Any]) -> dict[str, Any]:
        built = self.client.build_command(tool_id, params)
        reviewed = self.client.review_command(query, tool_id, params)
        return {
            "status": "ready" if reviewed.get("copy_allowed") else "blocked",
            "built": built,
            "review": reviewed,
            "executed": False,
        }
