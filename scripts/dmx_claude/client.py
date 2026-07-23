from __future__ import annotations

from typing import Any

from .config import Settings
from .embedded_config import EmbeddedConfigEngine
from .embedded_tools import build_command, load_catalog, parse_request, review_command


class ServiceError(RuntimeError):
    pass


class DMXServiceClient:
    """In-process facade for bundled JSON and small-tool capabilities.

    Standalone runtime never contacts JSON Agent or smalltools HTTP services.
    """

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or Settings.from_env()
        self.config_engine = EmbeddedConfigEngine(self.settings)
        self.catalog = load_catalog()
        self.tools = {
            str(tool["id"]): tool
            for tool in self.catalog.get("tools", [])
            if isinstance(tool, dict) and tool.get("id")
        }

    def _tool_cfg(self) -> dict[str, Any]:
        return {
            "base_url": self.settings.llm_url,
            "api_key": self.settings.llm_api_key,
            "model": self.settings.llm_model,
        }

    def status(self) -> dict[str, Any]:
        return {
            "runtime": "standalone",
            "config_engine": {
                "status": "embedded",
                "schema_count": len(self.config_engine.registry.schemas),
                "prompt_profile": self.settings.prompt_profile,
            },
            "smalltools": {
                "status": "embedded",
                "tool_count": len(self.tools),
                "source": self.catalog.get("source"),
            },
            "llm": {"url": self.settings.llm_url, "model": self.settings.llm_model},
        }

    def current_document(self) -> dict[str, Any]:
        raise ServiceError("独立版不维护全局文档；请从当前工作目录选择 JSON")

    def list_server_files(self) -> list[dict[str, Any]]:
        raise ServiceError("独立版不浏览后端服务器；请使用本地工作区文件选择器")

    def import_server_file(self, path: str) -> dict[str, Any]:
        raise ServiceError("独立版不导入后端服务器文件")

    def restore_document(self, document: dict[str, Any]) -> dict[str, Any]:
        raise ServiceError("独立版由 JsonWorkspace 负责原子写入和回撤")

    def plan_config(
        self,
        text: str,
        history: list[dict[str, str]] | None = None,
        document: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if document is None:
            raise ServiceError("配置规划必须传入当前选中的 JSON 文档")
        return self.config_engine.plan(text, history, document)

    def preview_config(
        self,
        operations: list[dict[str, Any]],
        document: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if document is None:
            raise ServiceError("配置预览必须传入当前选中的 JSON 文档")
        return self.config_engine.preview(operations, document)

    def apply_config(self, operations: list[dict[str, Any]]) -> dict[str, Any]:
        raise ServiceError("独立版禁止全局 apply；批准后只写入当前工作区文件")

    def find_tools(self, query: str) -> dict[str, Any]:
        return parse_request(query, self._tool_cfg())

    def _tool(self, tool_id: str) -> dict[str, Any]:
        tool = self.tools.get(tool_id)
        if tool is None:
            raise ServiceError(f"unknown tool_id: {tool_id}")
        return tool

    def build_command(self, tool_id: str, params: dict[str, Any]) -> dict[str, Any]:
        tool = self._tool(tool_id)
        return {
            **build_command(tool, params),
            "tool_id": tool_id,
            "risk": tool.get("risk", "safe"),
        }

    def review_command(
        self, query: str, tool_id: str, params: dict[str, Any]
    ) -> dict[str, Any]:
        return review_command(query, self._tool(tool_id), params, self._tool_cfg())
