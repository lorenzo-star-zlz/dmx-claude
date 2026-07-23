from __future__ import annotations

import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from .client import DMXServiceClient
from .config import Settings


@dataclass
class IntentDecision:
    intent: str
    confidence: float
    reason: str
    tool_parse: dict[str, Any] | None = None


class ModelIntentRouter:
    """High-precision config/tool gate with independent tool-route evidence."""

    CONFIDENCE_THRESHOLD = 0.92
    TOOL_MATCH_THRESHOLD = 0.80
    CONFLICT_THRESHOLD = 0.93
    FILE_TRANSFORM_TOOLS = {
        "lmh_temp_modify_dynibm_json",
        "lmh_modify_gui_sim_json",
        "formatJson",
    }

    def __init__(
        self,
        client: DMXServiceClient | None = None,
        settings: Settings | None = None,
    ):
        self.client = client or DMXServiceClient(settings)
        self.settings = settings or self.client.settings

    @staticmethod
    def _json_object(content: str) -> dict[str, Any]:
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if not match:
            raise RuntimeError("intent model did not return a JSON object")
        value = json.loads(match.group(0))
        if not isinstance(value, dict):
            raise RuntimeError("intent model returned a non-object value")
        return value

    def _classify(
        self,
        text: str,
        active_mode: str | None,
        selected_file: str | None,
        history: list[dict[str, str]] | None,
    ) -> dict[str, Any]:
        system = """你是 DMX-Claude 的高精度意图分流器。只能分类，不执行任务。

可选意图：
- config：修改 DMX 求解器 simulation JSON 内部的求解参数，例如边界条件、材料物性、控制参数、初场、MMR、GPU 卡号、时间步。结果应是 JSON 字段 diff。
- tool：运行已注册的小工具处理文件或计算结果，例如 CSV/日志/图片/probe/dmh/vtu 后处理、绘图、统计、转换、合并、监控或目录整理。即使输入是 JSON，只要目标是复制、转换、清理路径或生成新文件，也属于 tool。
- ambiguous：信息不足，或两类意图都合理。

必须根据“动作 + 处理对象 + 期望输出”判断，不能只看某个关键词。短回复可以继承 active_mode 和最近历史。没有充分把握必须选择 ambiguous，不得猜测。
严格输出 JSON：{"intent":"config|tool|ambiguous","confidence":0到1,"reason":"一句话证据"}。"""
        user = json.dumps({
            "text": text,
            "active_mode": active_mode,
            "selected_config_file": selected_file,
            "recent_history": (history or [])[-4:],
        }, ensure_ascii=False)
        payload = {
            "model": self.settings.llm_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0,
            "max_tokens": 300,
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
        return self._json_object(content)

    @staticmethod
    def _top_tool_confidence(parsed: dict[str, Any] | None) -> float:
        matches = (parsed or {}).get("matches") or []
        if not matches:
            return 0.0
        try:
            return max(0.0, min(1.0, float(matches[0].get("confidence") or 0)))
        except (TypeError, ValueError):
            return 0.0

    @staticmethod
    def _top_tool_id(parsed: dict[str, Any] | None) -> str:
        matches = (parsed or {}).get("matches") or []
        return str(matches[0].get("id") or "") if matches else ""

    @staticmethod
    def _strong_file_tool_request(text: str) -> bool:
        value = text.lower()
        file_markers = (
            ".csv", ".log", ".png", ".jpg", ".jpeg", ".probe", ".dmh",
            ".vtu", ".pvd", ".mp4", "目录", "文件夹",
        )
        action_markers = (
            "绘制", "画图", "统计", "分析", "提取", "转换", "合并", "整理",
            "监控", "后处理", "另存", "不覆盖", "保留原文件", "生成新的续算",
        )
        return any(marker in value for marker in file_markers) and any(
            marker in value for marker in action_markers
        )

    @staticmethod
    def _strong_config_request(text: str) -> bool:
        value = text.lower()
        domain_markers = (
            "入口", "出口", "边界", "温度", "压力", "普朗特", "化学反应",
            "时间步", "gpu", "卡号", "rotor", "转速", "rpm", "mmr", "初场",
        )
        action_markers = (
            "改", "设置", "开启", "关闭", "使用", "改用", "旋转", "绕", "调整",
        )
        return any(marker in value for marker in domain_markers) and any(
            marker in value for marker in action_markers
        )

    def route(
        self,
        text: str,
        active_mode: str | None = None,
        selected_file: str | None = None,
        history: list[dict[str, str]] | None = None,
    ) -> IntentDecision:
        # The intent model and the independently prompted smalltools router run
        # concurrently. Agreement gives a strong tool decision; disagreement is
        # surfaced instead of silently choosing the wrong mutation path.
        parsed_tools: dict[str, Any] | None = None
        classifier: dict[str, Any] | None = None
        with ThreadPoolExecutor(max_workers=2) as pool:
            intent_future = pool.submit(
                self._classify, text, active_mode, selected_file, history
            )
            tools_future = pool.submit(self.client.find_tools, text)
            try:
                classifier = intent_future.result()
            except Exception:
                classifier = {"intent": "ambiguous", "confidence": 0, "reason": "意图模型不可用"}
            try:
                parsed_tools = tools_future.result()
            except Exception:
                parsed_tools = None

        intent = str(classifier.get("intent") or "ambiguous").strip().lower()
        if intent not in {"config", "tool", "ambiguous"}:
            intent = "ambiguous"
        try:
            confidence = max(0.0, min(1.0, float(classifier.get("confidence") or 0)))
        except (TypeError, ValueError):
            confidence = 0.0
        reason = str(classifier.get("reason") or "模型未提供判断依据")[:300]
        tool_confidence = self._top_tool_confidence(parsed_tools)
        top_tool_id = self._top_tool_id(parsed_tools)

        if intent == "tool":
            model_is_clear = confidence >= self.CONFIDENCE_THRESHOLD or (
                confidence >= 0.85 and self._strong_file_tool_request(text)
            )
            if model_is_clear and tool_confidence >= self.TOOL_MATCH_THRESHOLD:
                return IntentDecision("tool", min(confidence, tool_confidence), reason, parsed_tools)
            return IntentDecision(
                "ambiguous", min(confidence, tool_confidence),
                f"工具意图证据不足：{reason}", parsed_tools,
            )
        if intent == "config":
            if confidence < self.CONFIDENCE_THRESHOLD:
                if (
                    confidence >= 0.85
                    and tool_confidence >= self.TOOL_MATCH_THRESHOLD
                    and self._strong_file_tool_request(text)
                ):
                    return IntentDecision("tool", tool_confidence, reason, parsed_tools)
                if (
                    confidence >= 0.85
                    and self._strong_config_request(text)
                    and not self._strong_file_tool_request(text)
                ):
                    return IntentDecision("config", confidence, reason, parsed_tools)
                return IntentDecision("ambiguous", confidence, f"配置意图置信度不足：{reason}", parsed_tools)
            if (
                tool_confidence >= self.CONFLICT_THRESHOLD
                and self._strong_file_tool_request(text)
            ):
                if top_tool_id in self.FILE_TRANSFORM_TOOLS:
                    return IntentDecision("tool", tool_confidence, reason, parsed_tools)
                return IntentDecision(
                    "ambiguous", min(confidence, tool_confidence),
                    f"配置判断与高置信工具匹配冲突：{reason}", parsed_tools,
                )
            return IntentDecision("config", confidence, reason, parsed_tools)
        return IntentDecision("ambiguous", confidence, reason, parsed_tools)
