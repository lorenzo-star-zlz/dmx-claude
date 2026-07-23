from __future__ import annotations

import json
import re
import urllib.request
from typing import Any

from .config import Settings


class ParameterExtractor:
    """Use the local model only to fill a selected registered tool schema."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or Settings.from_env()

    @staticmethod
    def _parse(content: str) -> dict[str, Any]:
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if not match:
            raise RuntimeError("模型未返回 JSON 参数对象")
        value = json.loads(match.group(0))
        if not isinstance(value, dict):
            raise RuntimeError("模型参数结果不是 JSON 对象")
        return value

    def extract(self, conversation: list[str], tool: dict[str, Any]) -> dict[str, Any]:
        params = tool.get("params") or []
        system = (
            "你是 DIMAXER 工具参数确认助手。工具已经选定，不得换工具，不得编造参数。"
            "从完整对话中提取用户明确给出的参数和值；不确定、缺失或模糊的必填参数必须放入 missing，"
            "绝不能猜测路径、编号、数量或危险操作目标。严格输出一个 JSON 对象："
            '{"tool_id":"id","params":{"参数名":"值"},"missing":["需要追问的问题"],'
            '"summary":"将要做什么"}。参数键只能来自工具定义。'
        )
        user = json.dumps(
            {"conversation": conversation, "tool": {
                "id": tool.get("id"), "summary": tool.get("summary"),
                "risk": tool.get("risk"), "params": params,
            }}, ensure_ascii=False,
        )
        payload = {
            "model": self.settings.llm_model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0,
            "max_tokens": 800,
            "response_format": {"type": "json_object"},
            "chat_template_kwargs": {"enable_thinking": False},
        }
        request = urllib.request.Request(
            self.settings.llm_url + "/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.settings.llm_api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.settings.timeout_seconds) as response:
            data = json.loads(response.read().decode("utf-8"))
        message = data["choices"][0]["message"]
        content = (message.get("content") or message.get("reasoning_content") or "").strip()
        result = self._parse(content)
        allowed = {str(item.get("name")) for item in params if item.get("name")}
        raw_values = result.get("params") if isinstance(result.get("params"), dict) else {}
        values = {key: value for key, value in raw_values.items() if key in allowed}
        # Automatically catalogued scripts often expose a synthetic optional
        # free-text `args` field. Requirement keywords are not command arguments.
        # Keep it only when the user explicitly supplied flags/arguments.
        if len(params) == 1 and params[0].get("name") == "args" and not params[0].get("required"):
            transcript = "\n".join(conversation).lower()
            explicit = any(marker in transcript for marker in ("--", "参数", "argument", "flag", "选项"))
            if not explicit:
                values.pop("args", None)
        # The model may ask for concepts the executable does not expose (for
        # example an output path when the script always auto-names its output).
        # Clarification is therefore derived from the registered schema only.
        missing: list[str] = []
        for parameter in params:
            if not parameter.get("required"):
                continue
            name = str(parameter.get("name", ""))
            value = values.get(name)
            if value is None or (isinstance(value, str) and not value.strip()):
                label = str(parameter.get("label") or name)
                missing.append(f"请提供{label}。")
        return {
            "tool_id": tool.get("id"),
            "params": values,
            "missing": missing[:4],
            "summary": str(result.get("summary") or "")[:300],
        }
