from __future__ import annotations

import json
from typing import Any

from .workflow import DMXClaude


def create_server():
    try:
        from fastmcp import FastMCP
    except ImportError as exc:
        raise RuntimeError("请先安装 MCP 依赖：pip install -e .[mcp]") from exc

    mcp = FastMCP("DMX-Claude")
    agent = DMXClaude()

    @mcp.tool
    def dmx_status() -> str:
        """Return JSON Agent and smalltools health and model information."""
        return json.dumps(agent.ask("/status"), ensure_ascii=False)

    @mcp.tool
    def plan_dmx_config(request: str) -> str:
        """Plan and validate a DMX JSON change. Never writes without a later confirmation."""
        return json.dumps(agent.ask("/config " + request), ensure_ascii=False)

    @mcp.tool
    def confirm_dmx_config(confirmation_token: str) -> str:
        """Re-preview and apply the exact pending change bound to a confirmation token."""
        return json.dumps(agent.confirm(confirmation_token), ensure_ascii=False)

    @mcp.tool
    def find_dmx_tools(request: str) -> str:
        """Find 1-3 registered DIMAXER helper scripts; does not execute anything."""
        return json.dumps(agent.ask("/tool " + request), ensure_ascii=False)

    @mcp.tool
    def prepare_dmx_command(request: str, tool_id: str, params: dict[str, Any]) -> str:
        """Build and review a shell command deterministically; never executes it."""
        return json.dumps(agent.prepare_command(request, tool_id, params), ensure_ascii=False)

    return mcp


def main() -> None:
    create_server().run()


if __name__ == "__main__":
    main()
