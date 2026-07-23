from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Iterable, Literal


Operation = Literal["set", "add", "delete"]


@dataclass(frozen=True)
class DiffRecord:
    op: Operation
    path: str
    before: Any
    after: Any


class JsonPathError(ValueError):
    pass


def parse_path(path: str) -> list[str | int | tuple[str, str]]:
    if not path:
        raise JsonPathError("path must not be empty")

    tokens: list[str | int | tuple[str, str]] = []
    for part in path.split("."):
        if not part:
            raise JsonPathError(f"invalid empty path segment in {path!r}")

        while "[" in part:
            head, rest = part.split("[", 1)
            if head:
                tokens.append(head)
            selector, tail = rest.split("]", 1)
            if selector == "-":
                tokens.append("-")
            elif selector.isdigit() or (selector.startswith("-") and selector[1:].isdigit()):
                tokens.append(int(selector))
            elif "=" in selector:
                key, value = selector.split("=", 1)
                if not key or not value:
                    raise JsonPathError(f"invalid selector [{selector}]")
                tokens.append((key, value))
            else:
                raise JsonPathError(f"unsupported selector [{selector}]")
            part = tail

        if part:
            tokens.append(part)
    return tokens


def _select(container: Any, token: str | int | tuple[str, str]) -> Any:
    if isinstance(token, int):
        if not isinstance(container, list):
            raise JsonPathError(f"expected list before index [{token}]")
        try:
            return container[token]
        except IndexError:
            raise JsonPathError(f"list index [{token}] out of range (length {len(container)})") from None

    if isinstance(token, tuple):
        if not isinstance(container, list):
            raise JsonPathError(f"expected list before selector [{token[0]}={token[1]}]")
        key, value = token
        for item in container:
            if isinstance(item, dict) and str(item.get(key)) == value:
                return item
        raise JsonPathError(f"no list item found for selector [{key}={value}]")

    if not isinstance(container, dict):
        raise JsonPathError(f"expected object before key {token!r}")
    if token not in container:
        raise JsonPathError(f"key {token!r} not found; use op=add to create new keys. available keys: {sorted(container)}")
    return container[token]


def _resolve_parent(document: Any, path: str) -> tuple[Any, str | int | tuple[str, str]]:
    tokens = parse_path(path)
    parent = document
    for token in tokens[:-1]:
        parent = _select(parent, token)
    return parent, tokens[-1]


def get_value(document: Any, path: str) -> Any:
    current = document
    for token in parse_path(path):
        current = _select(current, token)
    return current


def set_value(document: Any, path: str, value: Any) -> DiffRecord:
    parent, token = _resolve_parent(document, path)
    before = deepcopy(_select(parent, token))

    if isinstance(token, tuple):
        target = _select(parent, token)
        if not isinstance(value, dict):
            raise JsonPathError("setting a selected list item requires an object value")
        target.clear()
        target.update(value)
    else:
        parent[token] = value

    return DiffRecord("set", path, before, deepcopy(value))


def add_value(document: Any, path: str, value: Any) -> DiffRecord:
    parent, token = _resolve_parent(document, path)

    if isinstance(token, int):
        if not isinstance(parent, list):
            raise JsonPathError("numeric add target requires a list parent")
        parent.insert(token, value)
    elif isinstance(token, tuple):
        if not isinstance(parent, list):
            raise JsonPathError("selector add target requires a list parent")
        parent.append(value)
    else:
        if isinstance(parent, list):
            if token != "-":
                raise JsonPathError("list append path must end with [-]")
            parent.append(value)
        elif isinstance(parent, dict):
            if token in parent:
                raise JsonPathError(f"key {token!r} already exists")
            parent[token] = value
        else:
            raise JsonPathError("add target parent must be object or list")

    return DiffRecord("add", path, None, deepcopy(value))


def delete_value(document: Any, path: str) -> DiffRecord:
    parent, token = _resolve_parent(document, path)
    before = deepcopy(_select(parent, token))

    if isinstance(token, tuple):
        target = _select(parent, token)
        parent.remove(target)
    else:
        del parent[token]

    return DiffRecord("delete", path, before, None)


def find_missing_business_key(
    document: Any, path: str, op: str
) -> tuple[str, str, str, list[str]] | None:
    """确定性指代消解：返回路径中第一个在文档里找不到对应条目的业务键选择器信息。

    返回 (容器路径, 业务键名, 请求值, 现有可选值列表)，全部命中则返回 None。
    add 操作末尾的选择器表示向数组追加新条目，不要求已存在，故跳过。
    非业务键的结构性缺失（普通 key/索引不存在）返回 None，交给 apply 暴露原始错误。
    """
    tokens = parse_path(path)
    current = document
    prefix_parts: list[str] = []
    for index, token in enumerate(tokens):
        is_last = index == len(tokens) - 1
        if isinstance(token, tuple):
            key, value = token
            if op == "add" and is_last:
                return None
            if not isinstance(current, list):
                return None
            match = next(
                (item for item in current if isinstance(item, dict) and str(item.get(key)) == value),
                None,
            )
            if match is None:
                available = [
                    str(item.get(key))
                    for item in current
                    if isinstance(item, dict) and item.get(key) is not None
                ]
                return (".".join(prefix_parts), key, value, available)
            current = match
        else:
            try:
                current = _select(current, token)
            except JsonPathError:
                return None
            if isinstance(token, str):
                prefix_parts.append(token)
    return None


def apply_operations(document: Any, operations: Iterable[dict[str, Any]]) -> tuple[Any, list[DiffRecord]]:
    result = deepcopy(document)
    diffs: list[DiffRecord] = []
    for operation in operations:
        op = operation["op"]
        path = operation["path"]
        if op == "set":
            diffs.append(set_value(result, path, operation["value"]))
        elif op == "add":
            diffs.append(add_value(result, path, operation["value"]))
        elif op == "delete":
            diffs.append(delete_value(result, path))
        else:
            raise JsonPathError(f"unsupported op {op!r}")
    return result, diffs


def format_diff(diffs: Iterable[DiffRecord]) -> str:
    lines: list[str] = []
    for diff in diffs:
        lines.append(f"{diff.op.upper()} {diff.path}: {diff.before!r} -> {diff.after!r}")
    return "\n".join(lines)
