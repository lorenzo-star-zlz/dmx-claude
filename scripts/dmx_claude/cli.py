from __future__ import annotations

import argparse
import json
from typing import Any

from .workflow import DMXClaude


def _print(value: Any) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def main() -> int:
    parser = argparse.ArgumentParser(description="DMX-Claude 安全工作流客户端")
    sub = parser.add_subparsers(dest="command", required=True)
    ask = sub.add_parser("ask", help="规划配置修改或查找工具")
    ask.add_argument("text")
    sub.add_parser("chat", help="交互会话；可在同一进程中确认写回")
    sub.add_parser("status", help="查看后端状态")
    command = sub.add_parser("command", help="生成并审查命令（永不执行）")
    command.add_argument("query")
    command.add_argument("tool_id")
    command.add_argument("--params", default="{}", help="JSON 对象")
    args = parser.parse_args()

    agent = DMXClaude()
    if args.command == "status":
        _print(agent.ask("/status"))
    elif args.command == "ask":
        _print(agent.ask(args.text))
    elif args.command == "chat":
        print("DMX-Claude 已启动。使用 /config、/tool、/status；/confirm <token> 写回；/quit 退出。")
        while True:
            try:
                text = input("dmx> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not text:
                continue
            if text in {"/quit", "/exit"}:
                break
            if text.startswith("/confirm "):
                _print(agent.confirm(text.split(maxsplit=1)[1]))
            else:
                _print(agent.ask(text))
    else:
        params = json.loads(args.params)
        if not isinstance(params, dict):
            parser.error("--params 必须是 JSON 对象")
        _print(agent.prepare_command(args.query, args.tool_id, params))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
