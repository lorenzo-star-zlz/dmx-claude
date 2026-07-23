from __future__ import annotations

from typing import Any


def merge_system_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return messages with exactly one leading system message.

    sglang and some other strict OpenAI-compatible servers reject conversations
    where a system message appears after user/assistant turns. Agents may build
    multiple system blocks for prompts, instance context, and history reminders,
    so normalize them before any chat call.
    """
    system_parts: list[str] = []
    rest: list[dict[str, Any]] = []
    for message in messages:
        if message.get("role") == "system":
            system_parts.append(str(message.get("content", "")))
        else:
            rest.append(message)
    if not system_parts:
        return rest
    return [{"role": "system", "content": "\n\n".join(system_parts)}, *rest]
