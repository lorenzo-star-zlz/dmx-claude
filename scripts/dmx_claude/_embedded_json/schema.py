from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


TYPE_MAP = {
    "array": list,
    "boolean": bool,
    "integer": int,
    "number": (int, float),
    "object": dict,
    "string": str,
}

_SELECTOR_RE = re.compile(r"\[[^\]]*\]")


def normalize_path(path: str) -> str:
    """把具体路径中的选择器统一为 []，用于查找 schema spec。

    例如 boundary_info.far_field_conditions[bc_name=x].mach_inf
    -> boundary_info.far_field_conditions[].mach_inf
    """
    return _SELECTOR_RE.sub("[]", path)


@dataclass(frozen=True)
class ValidationIssue:
    level: str
    path: str
    message: str


class SchemaRegistry:
    def __init__(self, schemas: dict[str, dict[str, Any]]) -> None:
        self.schemas = schemas
        self.fields: dict[str, dict[str, Any]] = {}
        for schema in schemas.values():
            self.fields.update(schema.get("fields", {}))

    @classmethod
    def load_dir(cls, schema_dir: str | Path) -> "SchemaRegistry":
        schemas: dict[str, dict[str, Any]] = {}
        paths = sorted(Path(schema_dir).glob("*.json")) + sorted(Path(schema_dir).glob("*.yaml"))
        for path in paths:
            with path.open("r", encoding="utf-8") as f:
                schemas[path.stem] = json.load(f)
        return cls(schemas)

    def spec_for(self, path: str) -> dict[str, Any] | None:
        """按归一化路径查找 spec：精确匹配优先，其次模块级和数组级通配。"""
        norm = normalize_path(path)
        if norm in self.fields:
            return self.fields[norm]

        candidates: list[str] = []
        parts = norm.split(".")
        if len(parts) == 2 and "[]" not in norm:
            candidates.append(f"{parts[0]}.*")
        if "[]" in norm and not norm.endswith("[]"):
            head, leaf = norm.rsplit(".", 1)
            if head.endswith("[]"):
                container = head[: -len("[]")]
                root = container.split(".", 1)[0]
                candidates.append(f"{root}.*[].{leaf}")

        for candidate in candidates:
            if candidate in self.fields:
                return self.fields[candidate]
        return None

    def covers_prefix(self, path: str) -> bool:
        """schema 是否覆盖该路径下的任何字段（用于识别未知的容器键）。"""
        norm = normalize_path(path)
        if self.spec_for(norm) is not None:
            return True
        dot_prefix = norm + "."
        bracket_prefix = norm + "[]"
        wildcard_root = norm.split(".", 1)[0]
        for key in self.fields:
            if key.startswith(dot_prefix) or key.startswith(bracket_prefix):
                return True
            if key.startswith(f"{wildcard_root}.*"):
                return True
        return False

    def validate_field(self, path: str, value: Any) -> list[ValidationIssue]:
        spec = self.spec_for(path)
        if spec is None:
            return [ValidationIssue("warning", path, "schema 中未定义该字段，请检查拼写或求解器版本")]

        issues: list[ValidationIssue] = []
        # 类型是求解器的结构约束，永远硬校验；min/max/enum/length 若标了 instance_scoped
        # 表示该约束是从单一样本实例反推出来的、未必对其他实例成立，降级为警告不拦写回。
        constraint_level = "warning" if spec.get("instance_scoped") else "error"
        expected = spec.get("type")
        if expected:
            py_type = TYPE_MAP[expected]
            if expected == "integer":
                valid_type = isinstance(value, int) and not isinstance(value, bool)
            elif expected == "number":
                valid_type = isinstance(value, py_type) and not isinstance(value, bool)
            else:
                valid_type = isinstance(value, py_type)
            if not valid_type:
                issues.append(ValidationIssue("error", path, f"类型应为 {expected}"))
                return issues

        if "min" in spec and value < spec["min"]:
            issues.append(ValidationIssue(constraint_level, path, f"值不能小于 {spec['min']}"))
        if "max" in spec and value > spec["max"]:
            issues.append(ValidationIssue(constraint_level, path, f"值不能大于 {spec['max']}"))
        if "enum" in spec and value not in spec["enum"]:
            issues.append(ValidationIssue(constraint_level, path, f"值必须在 {spec['enum']} 中"))
        if spec.get("type") == "array":
            if "length" in spec and len(value) != spec["length"]:
                issues.append(ValidationIssue(constraint_level, path, f"数组长度应为 {spec['length']}"))
            item_type = spec.get("items")
            if item_type:
                expected_item = TYPE_MAP[item_type]
                for index, item in enumerate(value):
                    if item_type in ("number", "integer"):
                        ok = isinstance(item, expected_item) and not isinstance(item, bool)
                    else:
                        ok = isinstance(item, expected_item)
                    if not ok:
                        issues.append(ValidationIssue("error", f"{path}[{index}]", f"数组元素应为 {item_type}"))
        return issues
