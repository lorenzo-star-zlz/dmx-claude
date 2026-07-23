from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from typing import Any, Callable

from .client import DMXServiceClient, ServiceError
from .executor import LocalToolExecutor, ToolExecutionError
from .intent_router import IntentDecision, ModelIntentRouter
from .llm import ParameterExtractor
from .workspace import JsonWorkspace, WorkspaceError
from .workflow import DMXClaude


RESET = "\033[0m"
BOLD = "\033[1m"
CYAN = "\033[36m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"
DIM = "\033[2m"


def _color(code: str, text: str) -> str:
    return f"{code}{text}{RESET}" if sys.stdout.isatty() else text


def _short(value: Any, width: int = 120) -> str:
    text = json.dumps(value, ensure_ascii=False, separators=(", ", ": "))
    return text if len(text) <= width else text[: width - 1] + "…"


def _read_menu_key() -> str:
    if os.name == "nt":
        import msvcrt

        key = msvcrt.getwch()
        if key in ("\x00", "\xe0"):
            return {"H": "up", "P": "down"}.get(msvcrt.getwch(), "")
        return "enter" if key == "\r" else key

    import termios
    import tty

    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        key = os.read(fd, 1)
        if key in (b"\r", b"\n"):
            return "enter"
        if key == b"\x1b":
            rest = os.read(fd, 2)
            return {b"[A": "up", b"[B": "down"}.get(rest, "")
        return key.decode("utf-8", "ignore")
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def terminal_select(title: str, options: list[str]) -> int:
    if not options:
        raise ValueError("selection options cannot be empty")
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print(title)
        for index, option in enumerate(options, 1):
            print(f"  [{index}] {option}")
        value = input("请输入序号: ").strip()
        return int(value) - 1 if value.isdigit() and 1 <= int(value) <= len(options) else 0

    selected = 0
    print(_color(BOLD, f"\n{title}（↑/↓ 选择，回车确认）"))

    def render(first: bool = False) -> None:
        if not first:
            sys.stdout.write(f"\033[{len(options)}A")
        for index, label in enumerate(options):
            marker = "❯" if index == selected else " "
            color = GREEN if index == 0 else RED if label == "Decline" else CYAN
            sys.stdout.write("\r\033[2K" + _color(color if index == selected else DIM, f"{marker} {label}") + "\n")
        sys.stdout.flush()

    render(first=True)
    while True:
        key = _read_menu_key()
        if key == "up":
            selected = (selected - 1) % len(options)
            render()
        elif key == "down":
            selected = (selected + 1) % len(options)
            render()
        elif key == "enter":
            print(_color(GREEN if selected == 0 else CYAN, f"已选择 {options[selected]}"))
            return selected


def terminal_choice(title: str = "请选择") -> bool:
    """Return True for Approve and False for Decline."""
    return terminal_select(title, ["Approve", "Decline"]) == 0


def document_diff(before: Any, after: Any, path: str = "") -> list[dict[str, Any]]:
    """Small deterministic recursive diff used for rollback previews."""
    if isinstance(before, dict) and isinstance(after, dict):
        result: list[dict[str, Any]] = []
        for key in sorted(before.keys() | after.keys()):
            child = f"{path}.{key}" if path else str(key)
            if key not in before:
                result.append({"op": "add", "path": child, "before": None, "after": after[key]})
            elif key not in after:
                result.append({"op": "delete", "path": child, "before": before[key], "after": None})
            else:
                result.extend(document_diff(before[key], after[key], child))
        return result
    if before != after:
        return [{"op": "set", "path": path, "before": before, "after": after}]
    return []


@dataclass
class UndoRecord:
    before: dict[str, Any]
    after_digest: str
    diffs: list[dict[str, Any]]
    path: str


class TerminalSession:
    def __init__(
        self,
        agent: DMXClaude | None = None,
        client: DMXServiceClient | None = None,
        extractor: ParameterExtractor | None = None,
        chooser: Callable[[str], bool] | None = None,
        selector: Callable[[str, list[str]], int] | None = None,
        executor: LocalToolExecutor | None = None,
        intent_router: ModelIntentRouter | None = None,
        workspace: JsonWorkspace | None = None,
    ):
        self.client = client or DMXServiceClient()
        self.agent = agent or DMXClaude(self.client)
        self.extractor = extractor or ParameterExtractor(self.client.settings)
        self.choose = chooser or terminal_choice
        self.select = selector or terminal_select
        self.executor = executor or LocalToolExecutor(self.client.settings)
        self.intent_router = intent_router or ModelIntentRouter(self.client, self.client.settings)
        self.workspace = workspace or JsonWorkspace()
        self.mode: str | None = None
        self.forced_mode: str | None = None
        self.config_history: list[dict[str, str]] = []
        self.tool_conversation: list[str] = []
        self.pending_token: str | None = None
        self.pending_tool: dict[str, Any] | None = None
        self.pending_undo: UndoRecord | None = None
        self.last_undo: UndoRecord | None = None
        self.awaiting_file_selection = False
        self.awaiting_config_clarification = False
        self.awaiting_tool_details = False
        self.pending_auto_config_text: str | None = None
        self.server_files: list[dict[str, Any]] = []
        self.selected_file: str | None = None
        self.pending_file_digest: str | None = None

    def banner(self) -> None:
        print(_color(BOLD + CYAN, "DMX-Claude"), _color(DIM, "安全终端助手"))
        print("直接描述需求即可  /c 强制配置  /t 强制工具  /files 文件  cd 目录  pwd  /undo 回撤  /exit 退出")
        print(_color(DIM, f"工作目录：{self.workspace.directory}"))
        print(_color(DIM, "任何配置写入都会先显示 diff，再由你选择 Approve 或 Decline。"))

    @staticmethod
    def show_diff(diffs: list[dict[str, Any]], title: str = "配置 diff") -> None:
        print(_color(BOLD, f"\n{title}"))
        if not diffs:
            print(_color(DIM, "  无变化"))
            return
        for item in diffs:
            print(_color(CYAN, f"  {item.get('path', '?')}"))
            print(_color(RED, f"    - {_short(item.get('before'))}"))
            print(_color(GREEN, f"    + {_short(item.get('after'))}"))

    def switch(self, mode: str, forced: bool = True) -> None:
        self.mode = mode
        self.forced_mode = mode if forced else None
        self.pending_token = None
        self.pending_tool = None
        self.awaiting_config_clarification = False
        self.awaiting_tool_details = False
        if mode == "config":
            self.config_history = []
            self.last_undo = None
            self.pending_undo = None
            self.awaiting_file_selection = True
            self.server_files = self.workspace.list_json_files()
            print(_color(CYAN, "已进入 Config 模式。请先选择 JSON 文件。"))
            if sys.stdin.isatty() and sys.stdout.isatty():
                self.open_file_picker()
            else:
                self.show_files()
        else:
            self.tool_conversation = []
            print(_color(CYAN, "已进入 Tool 模式。请描述目标，DMX-Claude 会确认工具和参数。"))

    def show_files(self, files: list[dict[str, Any]] | None = None) -> None:
        items = files if files is not None else self.server_files
        print(_color(DIM, f"当前目录：{self.workspace.directory}"))
        if not items:
            print(_color(YELLOW, "当前目录没有可选择的 JSON；可输入 cd <目录> 后重试。"))
            return
        print(_color(BOLD, f"可选 JSON（共 {len(self.server_files)} 个）："))
        for item in items:
            try:
                number = self.server_files.index(item) + 1
            except ValueError:
                number = 0
            size_kb = int(item.get("size") or 0) / 1024
            path = str(item.get("path") or "")
            link = " -> " + str(item.get("target")) if item.get("symlink") else ""
            print(f"  [{number:>2}] {path}{link}  {_color(DIM, f'{size_kb:.1f} KiB')}")

    def open_file_picker(self) -> bool:
        while True:
            self.server_files = self.workspace.list_json_files()
            labels = [
                f"{item['name']}  {int(item.get('size') or 0) / 1024:.1f} KiB"
                + (f"  -> {item['target']}" if item.get("symlink") else "")
                for item in self.server_files
            ]
            change_index = len(labels)
            refresh_index = change_index + 1
            cancel_index = refresh_index + 1
            labels.extend(["切换目录（cd）", "刷新目录", "取消"])
            selected = self.select(
                f"选择 JSON｜{self.workspace.directory}", labels
            )
            if selected < len(self.server_files):
                self.select_file(str(self.server_files[selected]["path"]))
                return True
            if selected == change_index:
                value = input(_color(CYAN, "cd> ")).strip()
                if value:
                    self.change_directory(value)
                continue
            if selected == refresh_index:
                continue
            self.awaiting_file_selection = False
            self.pending_auto_config_text = None
            self.mode = None
            print(_color(DIM, "已取消文件选择。"))
            return False

    def select_file(self, value: str) -> None:
        text = value.strip()
        matches: list[dict[str, Any]] = []
        raw_path = os.path.expanduser(text)
        direct = raw_path if os.path.isabs(raw_path) else str(self.workspace.directory / raw_path)
        if os.path.isfile(direct) and direct.lower().endswith(".json"):
            matches = [{"path": direct, "name": os.path.basename(direct), "size": os.path.getsize(direct)}]
        if text.isdigit():
            index = int(text) - 1
            if 0 <= index < len(self.server_files):
                matches = [self.server_files[index]]
        if not matches:
            lowered = text.lower()
            exact = [item for item in self.server_files if lowered in {
                str(item.get("path", "")).lower(), str(item.get("name", "")).lower()
            }]
            matches = exact or [item for item in self.server_files if lowered in str(item.get("path", "")).lower()]
        if not matches:
            print(_color(YELLOW, "没有匹配到文件，请输入 /files 重新查看。"))
            return
        if len(matches) > 1:
            print(_color(YELLOW, f"匹配到 {len(matches)} 个文件，请继续输入更完整的路径或关键词："))
            self.show_files(matches)
            return
        selected = str(matches[0]["path"])
        snapshot = self.workspace.select(selected)
        self.selected_file = str(snapshot.display_path)
        self.awaiting_file_selection = False
        self.config_history = []
        validation = self.client.preview_config([], snapshot.document)
        report = validation.get("report") or {}
        print(_color(GREEN, f"已选择工作配置：{snapshot.display_path}"))
        if snapshot.display_path != snapshot.target_path:
            print(_color(YELLOW, f"实际写入目标：{snapshot.target_path}"))
        self.show_report(report, context="该文件")
        if self.pending_auto_config_text:
            pending_text = self.pending_auto_config_text
            self.pending_auto_config_text = None
            print(_color(CYAN, "继续处理刚才的配置需求。"))
            self.handle_config(pending_text)
        else:
            print(_color(CYAN, "现在请用自然语言描述要修改的配置。"))

    def change_directory(self, value: str) -> None:
        directory = self.workspace.change_directory(value)
        self.selected_file = None
        self.server_files = self.workspace.list_json_files()
        if self.mode == "config":
            self.awaiting_file_selection = True
        print(_color(GREEN, f"当前目录：{directory}"))
        if not self.server_files:
            print(_color(YELLOW, "该目录下没有 JSON 文件。"))

    @staticmethod
    def show_report(report: dict[str, Any], context: str = "校验结果") -> None:
        errors = report.get("errors") or []
        warnings = report.get("warnings") or []
        if errors:
            print(_color(RED, f"{context}有 {len(errors)} 条校验错误，将阻止写入："))
            for item in errors[:8]:
                print(_color(RED, f"  - {item.get('path', '?')}: {item.get('message', '')}"))
            if len(errors) > 8:
                print(_color(RED, f"  - 另有 {len(errors) - 8} 条"))
        # Unknown-schema warnings describe internal editable-field coverage and do
        # not affect the user's decision, so keep them out of the terminal UI.
        other = [
            item for item in warnings
            if "schema 中未定义" not in str(item.get("message") or "")
        ]
        if other:
            print(_color(YELLOW, f"{context}另有 {len(other)} 条业务校验警告："))
            for item in other[:8]:
                print(_color(YELLOW, f"  - {item.get('path', '?')}: {item.get('message', '')}"))

    def handle_config(self, text: str) -> None:
        # A new natural-language turn supersedes an older unapproved proposal.
        self.awaiting_config_clarification = False
        self.pending_token = None
        self.pending_undo = None
        snapshot = self.workspace.read_snapshot()
        self.pending_file_digest = snapshot.digest
        result = self.agent.ask(
            "/config " + text,
            self.config_history or None,
            document=snapshot.document,
        )
        self.config_history.append({"role": "user", "content": text})
        if result["status"] == "needs_clarification":
            clarifications = result.get("clarifications") or []
            if clarifications:
                self.resolve_clarifications(text, clarifications)
                return
            questions = result.get("questions") or [
                item.get("question") for item in result.get("clarifications", []) if item.get("question")
            ]
            message = "\n".join(f"- {question}" for question in questions if question)
            self.config_history.append({"role": "assistant", "content": message})
            self.awaiting_config_clarification = True
            print(_color(YELLOW, "还需要确认："))
            print(message or "请补充目标、参数或数值。")
            return
        plan = result.get("plan") or {}
        if result["status"] == "awaiting_confirmation":
            self.pending_token = result["confirmation_token"]
            operations = plan.get("operations") or []
            self.config_history.append({
                "role": "assistant",
                "content": "建议操作：" + json.dumps(operations, ensure_ascii=False),
            })
            self.show_diff(plan.get("diffs") or [])
            report = plan.get("report") or {}
            self.show_report(report)
            self.decide("是否应用这次配置修改？")
        else:
            print(_color(GREEN, "当前配置已经满足要求，没有需要应用的修改。"))
            self.mode = None

    def resolve_clarifications(self, request: str, clarifications: list[dict[str, Any]]) -> None:
        selected_operations: list[dict[str, Any]] = []
        selected_labels: list[str] = []
        for clarification in clarifications:
            kind = clarification.get("kind")
            if kind == "value":
                path = str(clarification.get("path") or "")
                suggestions = clarification.get("suggestions") or []
                print(_color(BOLD, f"\n需要确认数值：{path}"))
                print(f"  当前值：{_short(clarification.get('current'))}")
                if clarification.get("description"):
                    print(f"  说明：{clarification['description']}")
                if clarification.get("constraints"):
                    print(f"  约束：{_short(clarification['constraints'])}")
                labels = [str(value) for value in suggestions] + ["自定义输入"]
                index = self.select("请选择目标数值", labels)
                if index == len(labels) - 1:
                    custom = input("请输入明确目标值: ").strip()
                    self.config_history.append({"role": "assistant", "content": f"请给出 {path} 的明确目标值。"})
                    self.handle_config(f"将 {path} 设置为 {custom}")
                    return
                value = suggestions[index]
                selected_operations.append({"op": "set", "path": path, "value": value})
                selected_labels.append(f"{path}={value}")
            elif kind == "choice":
                options = [item for item in clarification.get("options") or [] if isinstance(item, dict)]
                if not options:
                    continue
                question = str(clarification.get("question") or "请选择参数方案")
                labels = [str(item.get("label") or f"方案 {index + 1}") for index, item in enumerate(options)]
                labels.append("自定义输入")
                index = self.select(question, labels)
                if index == len(options):
                    custom = input("请补充明确的参数、对象或数值: ").strip()
                    self.config_history.append({"role": "assistant", "content": question})
                    self.handle_config(custom)
                    return
                option = options[index]
                selected_operations.extend(
                    item for item in option.get("operations") or [] if isinstance(item, dict)
                )
                selected_labels.append(labels[index])
            else:
                question = str(clarification.get("question") or clarification.get("reason") or "请补充信息")
                self.config_history.append({"role": "assistant", "content": question})
                print(_color(YELLOW, question))
                return
        if not selected_operations:
            print(_color(YELLOW, "服务器没有提供可应用的澄清候选，请继续补充具体参数。"))
            return
        label = "; ".join(selected_labels)
        snapshot = self.workspace.read_snapshot()
        self.pending_file_digest = snapshot.digest
        staged = self.agent.stage_operations(
            request + " -> " + label,
            selected_operations,
            document=snapshot.document,
        )
        if staged.get("status") != "awaiting_confirmation":
            print(_color(RED, "候选操作未通过预览校验：" + _short(staged, 600)))
            return
        self.pending_token = staged["confirmation_token"]
        plan = staged["plan"]
        self.config_history.append({"role": "assistant", "content": "用户选择：" + label})
        self.show_diff(plan.get("diffs") or [], "澄清后的配置 diff")
        self.decide("是否应用这个澄清后的修改？")

    def _selected_tool(self, parse: dict[str, Any]) -> dict[str, Any] | None:
        matches = parse.get("matches") or []
        if not matches:
            return None
        top = matches[0]
        confidence = float(top.get("confidence") or 0)
        if len(matches) > 1 and confidence < 0.75:
            print(_color(YELLOW, "候选工具不够明确："))
            for match in matches[:3]:
                print(f"- {match.get('id')}: {match.get('reason', '')}")
            print("请继续描述，或直接说要使用哪个工具。")
            return None
        return top.get("tool") if isinstance(top.get("tool"), dict) else None

    def handle_tool(self, text: str, parsed: dict[str, Any] | None = None) -> None:
        self.awaiting_tool_details = False
        self.pending_tool = None
        self.tool_conversation.append(text)
        query = "\n".join(self.tool_conversation)
        parsed = parsed or self.client.find_tools(query)
        tool = self._selected_tool(parsed)
        if not tool:
            self.awaiting_tool_details = True
            questions = parsed.get("clarify_questions") or []
            if questions:
                print(_color(YELLOW, "还需要确认："))
                for question in questions:
                    print(f"- {question}")
            elif not (parsed.get("matches") or []):
                print(_color(YELLOW, "暂未匹配到工具，请补充处理对象和期望输出。"))
            return
        extracted = self.extractor.extract(self.tool_conversation, tool)
        if extracted["missing"]:
            self.awaiting_tool_details = True
            print(_color(YELLOW, f"已选择工具：{tool['id']}"))
            for question in extracted["missing"]:
                print(f"- {question}")
            return
        prepared = self.agent.prepare_command(query, tool["id"], extracted["params"])
        self.pending_tool = {"tool": tool, "params": extracted["params"], "prepared": prepared}
        print(_color(BOLD, "\n工具确认"))
        print(f"  工具：{tool['id']}  风险：{tool.get('risk', 'unknown')}")
        print(f"  任务：{extracted['summary'] or tool.get('summary', '')}")
        print(f"  参数：{_short(extracted['params'], 500)}")
        print(_color(GREEN, f"  命令：{prepared['built'].get('command', '')}"))
        if prepared["status"] == "blocked":
            print(_color(RED, "审查未通过：" + _short(prepared["review"].get("issues"), 500)))
            self.pending_tool = None
            self.mode = None
            self.tool_conversation = []
        else:
            self.decide("是否批准交付这条命令？")

    def decline(self) -> None:
        if self.pending_undo:
            self.pending_undo = None
            print(_color(YELLOW, "已取消回撤，当前配置保持不变。"))
        elif self.pending_token:
            self.pending_token = None
            self.mode = None
            self.awaiting_config_clarification = False
            print(_color(YELLOW, "已放弃本次配置修改，可继续用自然语言提出新方案。"))
        elif self.pending_tool:
            self.pending_tool = None
            self.mode = None
            self.awaiting_tool_details = False
            self.tool_conversation = []
            print(_color(YELLOW, "已放弃这条命令，可继续补充工具或参数要求。"))

    def decide(self, title: str) -> None:
        if self.choose(title):
            self.approve()
        else:
            self.decline()

    def approve(self) -> None:
        if self.pending_undo:
            snapshot = self.workspace.read_snapshot()
            if str(snapshot.display_path) != self.pending_undo.path:
                print(_color(RED, "回撤被阻止：当前选择的不是原修改文件。"))
                self.pending_undo = None
                return
            if snapshot.digest != self.pending_undo.after_digest:
                print(_color(RED, "回撤被阻止：配置在本次修改后又发生了变化，不能整份覆盖。"))
                self.pending_undo = None
                return
            result = self.workspace.write_document(
                self.pending_undo.before, snapshot.digest
            )
            print(_color(GREEN, f"回撤完成：{result.get('file')}"))
            self.last_undo = None
            self.pending_undo = None
            return
        if self.pending_token:
            before = self.workspace.read_snapshot()
            if self.pending_file_digest and before.digest != self.pending_file_digest:
                self.pending_token = None
                print(_color(RED, "写入被阻止：目标 JSON 在规划后已被其他进程修改，请重新提出需求。"))
                return
            result = self.agent.confirm(
                self.pending_token, current_document=before.document
            )
            if result.get("status") != "complete":
                if result.get("reason") == "validation_failed":
                    report = ((result.get("preview") or {}).get("report") or {})
                    print(_color(RED, "修改未完成：本次修改引入了新的校验错误。"))
                    self.show_report(report, context="本次修改")
                else:
                    print(_color(RED, "修改未完成：" + _short(result, 600)))
                return
            self.pending_token = None
            updated = (result.get("result") or {}).get("updated")
            if not isinstance(updated, dict):
                print(_color(RED, "修改未完成：JSON Agent 未返回更新后的文档。"))
                return
            write_result = self.workspace.write_document(updated, before.digest)
            after = self.workspace.read_snapshot()
            diffs = document_diff(before.document, after.document)
            self.last_undo = UndoRecord(
                before.document, after.digest, diffs, str(before.display_path)
            )
            self.mode = None
            self.awaiting_config_clarification = False
            self.show_diff(diffs, "已应用的 diff")
            print(_color(DIM, f"备份：{write_result.get('backup')}"))
            print(_color(GREEN, "配置修改完成。若不满意，输入 /undo 预览回撤。"))
            return
        if self.pending_tool:
            pending = self.pending_tool
            self.pending_tool = None
            command = pending["prepared"]["built"].get("command", "")
            print(_color(GREEN, "命令已批准，开始执行："))
            print(command)

            def show_output(stream: str, line: str) -> None:
                print(_color(RED if stream == "stderr" else DIM, line.rstrip("\n")))

            try:
                result = self.executor.execute(
                    pending["tool"], pending["prepared"]["built"], show_output
                )
            except ToolExecutionError as exc:
                print(_color(RED, f"执行被阻止：{exc}"))
                self.mode = None
                self.tool_conversation = []
                return
            duration = result.get("duration_seconds", 0)
            return_code = result.get("returncode")
            if return_code == 0:
                print(_color(GREEN, f"工具执行完成（退出码 0，耗时 {duration}s）。"))
            else:
                print(_color(RED, f"工具执行失败（退出码 {return_code}，耗时 {duration}s）。"))
            self.mode = None
            self.awaiting_tool_details = False
            self.tool_conversation = []
            return
        print(_color(YELLOW, "当前没有等待批准的修改、回撤或命令。"))

    def undo(self) -> None:
        if not self.last_undo:
            print(_color(YELLOW, "当前会话没有可回撤的配置修改。"))
            return
        current = self.workspace.read_snapshot()
        if str(current.display_path) != self.last_undo.path:
            print(_color(RED, "无法回撤：当前选择的不是原修改文件。"))
            return
        if current.digest != self.last_undo.after_digest:
            print(_color(RED, "无法回撤：配置已被其他操作修改。请重新检查当前文件。"))
            return
        reverse = document_diff(current.document, self.last_undo.before)
        self.pending_undo = self.last_undo
        self.show_diff(reverse, "回撤 diff")
        self.decide("是否执行这次回撤？")

    def dispatch_intent(self, decision: IntentDecision, text: str) -> None:
        intent = decision.intent
        if intent == "ambiguous":
            print(_color(YELLOW, f"暂不能安全自动分流：{decision.reason}"))
            selected = self.select(
                "这次需求属于哪一类？",
                ["取消", "修改 JSON 配置", "运行小工具"],
            )
            if selected == 0:
                print(_color(DIM, "已取消本次请求。可以补充处理对象和期望输出后重试。"))
                return
            intent = "config" if selected == 1 else "tool"

        print(_color(DIM, f"自动分流：{'配置修改' if intent == 'config' else '小工具'}"
                          f"（置信度 {decision.confidence:.0%}）"))
        if intent == "config":
            self.mode = "config"
            self.forced_mode = None
            self.config_history = []
            if self.selected_file:
                self.handle_config(text)
            else:
                self.pending_auto_config_text = text
                self.switch("config", forced=False)
            return

        self.mode = "tool"
        self.forced_mode = None
        self.tool_conversation = []
        self.handle_tool(text, decision.tool_parse)

    def handle_auto(self, text: str) -> None:
        history = self.config_history if self.mode == "config" else None
        decision = self.intent_router.route(
            text,
            active_mode=self.mode,
            selected_file=self.selected_file,
            history=history,
        )
        self.dispatch_intent(decision, text)

    def handle(self, text: str) -> bool:
        value = text.strip()
        if not value:
            return True
        if value == "/exit":
            return False
        if value == "pwd":
            print(self.workspace.directory); return True
        if value == "cd":
            print(_color(YELLOW, "用法：cd <目录>，例如 cd ../case 或 cd /data/case")); return True
        if value.startswith("cd "):
            try:
                self.change_directory(value[3:].strip())
            except WorkspaceError as exc:
                print(_color(RED, str(exc)))
            return True
        if value == "/c":
            self.switch("config"); return True
        if value == "/t":
            self.switch("tool"); return True
        if value == "/files":
            self.mode = "config"
            self.awaiting_file_selection = True
            self.server_files = self.workspace.list_json_files()
            if sys.stdin.isatty() and sys.stdout.isatty():
                self.open_file_picker()
            else:
                self.show_files()
            return True
        if value == "/approve":
            print(_color(YELLOW, "无需输入 /approve；每次提案后会自动出现 Approve/Decline 菜单。")); return True
        if value == "/undo":
            self.undo(); return True
        if value == "/help":
            self.banner(); return True
        try:
            if self.mode == "config" and self.awaiting_file_selection:
                self.select_file(value)
            elif self.forced_mode == "config" or self.awaiting_config_clarification:
                self.forced_mode = None
                self.handle_config(value)
            elif self.forced_mode == "tool" or self.awaiting_tool_details:
                self.forced_mode = None
                self.handle_tool(value)
            else:
                self.handle_auto(value)
        except (RuntimeError, ServiceError, OSError, ValueError, KeyError) as exc:
            print(_color(RED, f"处理失败：{type(exc).__name__}: {exc}"))
        return True

    def run(self) -> int:
        self.banner()
        while True:
            if self.mode == "config" and self.awaiting_file_selection:
                prompt = "config-file"
            elif self.mode == "config":
                label = self.selected_file.rsplit("/", 1)[-1] if self.selected_file else "config"
                prompt = f"config:{label[:24]}"
            else:
                prompt = "tool" if self.mode == "tool" else "dmx"
            try:
                text = input(_color(CYAN, f"{prompt}> "))
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not self.handle(text):
                break
        print("已退出 DMX-Claude。")
        return 0


def main() -> int:
    return TerminalSession().run()


if __name__ == "__main__":
    raise SystemExit(main())
