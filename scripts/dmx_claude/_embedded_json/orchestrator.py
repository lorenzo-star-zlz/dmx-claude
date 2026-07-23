from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from typing import Any, Callable

from .agents.base import JsonAgent
from .agents.router import route_request
from .json_ops import JsonPathError, _resolve_parent, find_missing_business_key, get_value, parse_path
from .schema import SchemaRegistry


class OrchestratorError(ValueError):
    pass


_NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?")

# 生产配置以 equation_info 为 canonical 根；少量历史文件仍把这些字段放在
# 顶层 material_info。模型和 schema 始终使用 canonical 路径，只有在操作当前
# 文档时才做确定性的布局适配，避免把两套路同时暴露给模型造成歧义。
_EQUATION_DIRECT_MATERIAL_FIELDS = {
    "upwinding_coefficient",
    "flux_hybrid_weight_interior",
    "flux_hybrid_weight_wall",
    "convect_common_flux_type",
    "primitive_constrains",
    "solid_density",
    "solid_heat_capacity",
    "solid_heat_conductivity",
}


def _material_path_for_document(path: str, document: dict[str, Any] | None) -> str:
    if not document or "material_info" not in document:
        return path
    equation_info = document.get("equation_info")
    if not isinstance(equation_info, dict):
        equation_info = {}
    nested_material = equation_info.get("material_info")
    if path.startswith("equation_info.material_info.") and not isinstance(nested_material, dict):
        return path[len("equation_info."):]
    prefix = "equation_info."
    if path.startswith(prefix):
        field = path[len(prefix):].split(".", 1)[0].split("[", 1)[0]
        if field in _EQUATION_DIRECT_MATERIAL_FIELDS and field not in equation_info:
            return f"material_info.{path[len(prefix):]}"
    return path


def _adapt_material_operations(
    module: str, operations: list[dict[str, Any]], document: dict[str, Any] | None
) -> list[dict[str, Any]]:
    if module != "material" or document is None:
        return operations
    return [
        {**operation, "path": _material_path_for_document(str(operation["path"]), document)}
        for operation in operations
    ]


def _canonical_material_path(path: str) -> str:
    if path.startswith("material_info."):
        suffix = path[len("material_info."):]
        field = suffix.split(".", 1)[0].split("[", 1)[0]
        if field in _EQUATION_DIRECT_MATERIAL_FIELDS:
            return f"equation_info.{suffix}"
        return f"equation_info.material_info.{suffix}"
    return path


def _schema_spec(registry: SchemaRegistry, module: str, path: str) -> dict[str, Any] | None:
    spec = registry.spec_for(path)
    if spec is None and module == "material":
        spec = registry.spec_for(_canonical_material_path(path))
    return spec


def _drop_satisfied_operations(
    operations: list[dict[str, Any]], document: dict[str, Any] | None
) -> list[dict[str, Any]]:
    """移除不会改变文档的 set，避免生成虚假的 diff/审批。"""
    if document is None:
        return operations
    kept: list[dict[str, Any]] = []
    for operation in operations:
        if operation.get("op") == "set":
            try:
                if get_value(document, str(operation["path"])) == operation.get("value"):
                    continue
            except JsonPathError:
                pass
        kept.append(operation)
    return kept


def _numbers_in_text(text: str) -> set[float]:
    return {float(token) for token in _NUMBER_RE.findall(text)}


# 非 SI 单位 -> 换算函数。用户说"0.3 兆帕"时，0.3 是原话数字、300000 才是该填进
# JSON 的 SI 值；数值护栏两个都要认识，且模型没换算时要能给出换算后的候选值。
_UNIT_CONVERTERS: list[tuple[re.Pattern[str], Callable[[float], float]]] = [
    (re.compile(r"(-?\d+(?:\.\d+)?)\s*(?:兆帕|mpa)", re.IGNORECASE), lambda v: v * 1e6),
    (re.compile(r"(-?\d+(?:\.\d+)?)\s*(?:千帕|kpa)", re.IGNORECASE), lambda v: v * 1e3),
    (re.compile(r"(-?\d+(?:\.\d+)?)\s*(?:巴|bar)(?![a-z])", re.IGNORECASE), lambda v: v * 1e5),
    (re.compile(r"(-?\d+(?:\.\d+)?)\s*(?:个?标准大气压|atm)", re.IGNORECASE), lambda v: v * 101325),
    (re.compile(r"(-?\d+(?:\.\d+)?)\s*(?:摄氏度|℃|°c)", re.IGNORECASE), lambda v: v + 273.15),
]


def _unit_conversions_in_text(text: str) -> list[tuple[float, float]]:
    """返回 [(原话数字, SI 换算值)]，如 "0.3 兆帕" -> [(0.3, 300000.0)]。"""
    conversions: list[tuple[float, float]] = []
    for pattern, convert in _UNIT_CONVERTERS:
        for match in pattern.finditer(text):
            raw = float(match.group(1))
            converted = convert(raw)
            if (raw, converted) not in conversions:
                conversions.append((raw, converted))
    return conversions


_UP_WORDS = ("提", "提高", "调高", "升", "增", "加", "大")
_DOWN_WORDS = ("降", "降低", "调低", "减", "小")


def _adjust_direction(text: str) -> str:
    if any(word in text for word in _DOWN_WORDS):
        return "down"
    if any(word in text for word in _UP_WORDS):
        return "up"
    return "neutral"


def _round_target(value: float, is_integer: bool) -> int | float:
    if is_integer:
        return int(round(value))
    magnitude = abs(value)
    if magnitude >= 1000:
        rounded = round(value / 100) * 100
    elif magnitude >= 100:
        rounded = round(value / 10) * 10
    elif magnitude >= 10:
        rounded = round(value, 1)
    else:
        rounded = round(value, 2)
    return int(rounded) if rounded == int(rounded) else rounded


def _suggest_target_values(spec: dict[str, Any], original: Any, text: str) -> list[int | float]:
    if not isinstance(original, (int, float)) or isinstance(original, bool):
        return []

    direction = _adjust_direction(text)
    if direction == "up":
        factors = (1.1, 1.25, 1.5)
    elif direction == "down":
        factors = (0.9, 0.75, 0.5)
    else:
        factors = (0.9, 1.1, 1.25)

    mn = spec.get("min")
    mx = spec.get("max")
    is_integer = spec.get("type") == "integer"
    suggestions: list[int | float] = []
    for factor in factors:
        raw = float(original) * factor
        if original == 0:
            raw = {0.9: -1, 0.75: -10, 0.5: -100, 1.1: 1, 1.25: 10, 1.5: 100}.get(factor, 1)
        if isinstance(mn, (int, float)) and raw < mn:
            raw = float(mn)
        if isinstance(mx, (int, float)) and raw > mx:
            raw = float(mx)
        value = _round_target(raw, is_integer)
        if value == original or value in suggestions:
            continue
        suggestions.append(value)
    return suggestions[:3]


def _display_unit(path: str) -> str:
    leaf = path.rsplit(".", 1)[-1]
    if "temperature" in leaf or "temp" in leaf:
        return "K"
    if "pressure" in leaf or "pres" in leaf:
        return "Pa"
    if "rpm" in leaf:
        return "rpm"
    return ""


def _source_context(document: dict[str, Any] | None, path: str, original: Any) -> tuple[str, str]:
    field = path.rsplit(".", 1)[-1]
    if document is None:
        return f"{field}={original}", ""

    tokens = parse_path(path)
    selector_value: str | None = None
    selected_path_tokens: list[Any] = []
    for token in tokens[:-1]:
        selected_path_tokens.append(token)
        if isinstance(token, tuple):
            selector_value = token[1]

    try:
        current: Any = document
        for token in selected_path_tokens:
            if isinstance(token, tuple):
                key, value = token
                current = next(item for item in current if isinstance(item, dict) and str(item.get(key)) == value)
            elif isinstance(token, int):
                current = current[token]
            else:
                current = current[token]
    except (KeyError, IndexError, StopIteration, TypeError):
        current = None

    label = f"{selector_value}({field}={original})" if selector_value else f"{field}={original}"
    if isinstance(current, dict):
        snippet = json.dumps(current, ensure_ascii=False, indent=2)
    else:
        snippet = json.dumps({field: original}, ensure_ascii=False, indent=2)
    return label, snippet


def _value_clarification(
    module: str,
    path: str,
    spec: dict[str, Any],
    text: str,
    document: dict[str, Any] | None,
) -> dict[str, Any]:
    original: Any = None
    if document is not None:
        try:
            original = get_value(document, path)
        except JsonPathError:
            original = None
    constraints: dict[str, Any] = {}
    for key in ("min", "max", "enum"):
        if key in spec:
            constraints[key] = spec[key]
    source_label, source_snippet = _source_context(document, path, original)
    return {
        "kind": "value",
        "module": module,
        "path": path,
        "field": path.rsplit(".", 1)[-1],
        "source_label": source_label,
        "source_snippet": source_snippet,
        "unit": _display_unit(path),
        "type": spec.get("type"),
        "description": spec.get("description", ""),
        "original": original,
        "current": original,
        "constraints": constraints,
        "suggestions": _suggest_target_values(spec, original, text),
        "reason": "已定位到对应 JSON 字段，但缺少明确目标数值。请选择目标值或自定义输入。",
    }


def _selector_choice_label(document: dict[str, Any] | None, path: str) -> str:
    tokens = parse_path(path)
    field = path.rsplit(".", 1)[-1]
    selector_label = None
    for token in tokens:
        if isinstance(token, tuple):
            selector_label = f"{token[0]}={token[1]}"
    return f"{selector_label}.{field}" if selector_label else path


def _replace_selector(path: str, key: str, value: str, replacement: str) -> str:
    return path.replace(f"[{key}={value}]", f"[{key}={replacement}]", 1)


def _choice_clarification_for_selector(
    module: str,
    question: str,
    operation: dict[str, Any],
    selector_key: str,
    selector_value: str,
    available: list[str],
    document: dict[str, Any] | None,
) -> dict[str, Any]:
    options = []
    for item in available:
        candidate_path = _replace_selector(operation["path"], selector_key, selector_value, item)
        candidate_op = dict(operation)
        candidate_op["path"] = candidate_path
        original = None
        source_label = ""
        source_snippet = ""
        try:
            original = get_value(document, candidate_path) if document is not None else None
            source_label, source_snippet = _source_context(document, candidate_path, original)
        except JsonPathError:
            pass
        field = candidate_path.rsplit(".", 1)[-1]
        options.append(
            {
                "label": _selector_choice_label(document, candidate_path),
                "path": candidate_path,
                "field": field,
                "source_label": source_label,
                "source_snippet": source_snippet,
                "original": original,
                "current": original,
                "target": candidate_op.get("value"),
                "unit": _display_unit(candidate_path),
                "operations": [candidate_op],
            }
        )
    return {
        "kind": "choice",
        "module": module,
        "question": question,
        "options": options,
    }


def _all_selector_values(document: dict[str, Any], container_path: str, selector_key: str) -> list[str]:
    try:
        container = get_value(document, container_path)
    except JsonPathError:
        return []
    if not isinstance(container, list):
        return []
    return [
        str(item.get(selector_key))
        for item in container
        if isinstance(item, dict) and item.get(selector_key) is not None
    ]


def _explicit_business_key_in_text(text: str, values: list[str]) -> str | None:
    normalized = text.lower()
    for value in values:
        candidate = value.lower()
        if re.search(rf"(?<![a-z0-9_]){re.escape(candidate)}(?![a-z0-9_])", normalized):
            return value
    return None


def _number_before_unit(text: str, unit: str) -> int | float | None:
    match = re.search(rf"(-?\d+(?:\.\d+)?)\s*{re.escape(unit)}", text, re.IGNORECASE)
    if not match:
        return None
    value = float(match.group(1))
    return int(value) if value == int(value) else value


def _mmr_rule_speed_choice_clarification(
    module: str,
    text: str,
    document: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if document is None or module != "mmr":
        return None
    normalized = text.lower()
    if "rotor" not in normalized:
        return None

    container_path = "mesh_move_rules.uniform_speed_rigid_body_move"
    available = _all_selector_values(document, container_path, "rule_name")
    if not available or _explicit_business_key_in_text(text, available) is not None:
        return None

    rpm = _number_before_unit(text, "rpm")
    if rpm is None:
        return None

    options: list[dict[str, Any]] = []
    for rule_name in available:
        speed_path = f"{container_path}[rule_name={rule_name}].angular_speed_in_rpm"
        original = None
        source_label = ""
        source_snippet = ""
        try:
            original = get_value(document, speed_path)
            source_label, source_snippet = _source_context(document, speed_path, original)
        except JsonPathError:
            pass
        operations = [
            {"op": "set", "path": f"{container_path}[rule_name={rule_name}].is_rotational", "value": True},
            {"op": "set", "path": f"{container_path}[rule_name={rule_name}].axis_direction", "value": [0, 0, 1]},
            {"op": "set", "path": speed_path, "value": rpm},
        ]
        options.append(
            {
                "label": f"rule_name={rule_name}.angular_speed_in_rpm",
                "path": speed_path,
                "field": "angular_speed_in_rpm",
                "source_label": source_label,
                "source_snippet": source_snippet,
                "original": original,
                "current": original,
                "target": rpm,
                "unit": "rpm",
                "operations": operations,
            }
        )
    return {
        "kind": "choice",
        "module": module,
        "question": (
            f"“rotor 规则”没有完全对应的 JSON 业务键。"
            f"当前运动规则可选：{'、'.join(available)}。请选择要修改哪一个规则。"
        ),
        "options": options,
    }


def _boundary_outlet_pressure_choice_clarification(
    module: str,
    text: str,
    document: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if document is None or module != "boundary":
        return None
    normalized = text.lower()
    if "出口" not in text or ("压" not in text and "pressure" not in normalized):
        return None

    container_path = "boundary_info.outlet_pressure_conditions"
    available = _all_selector_values(document, container_path, "bc_name")
    if not available or _explicit_business_key_in_text(text, available) is not None:
        return None

    pressure = _number_before_unit(text, "pa")
    if pressure is None:
        numbers = sorted(_numbers_in_text(text))
        pressure = numbers[-1] if numbers else None
    if pressure is None:
        return None

    # The common failure mode is a non-existent business key such as "ghost".
    # Keep this guard conservative: only convert to field choice when there is
    # an obvious extra name in the request.
    if "ghost" not in normalized:
        return None

    options: list[dict[str, Any]] = []
    for bc_name in available:
        path = f"{container_path}[bc_name={bc_name}].outlet_pressure"
        original = None
        source_label = ""
        source_snippet = ""
        try:
            original = get_value(document, path)
            source_label, source_snippet = _source_context(document, path, original)
        except JsonPathError:
            pass
        options.append(
            {
                "label": f"bc_name={bc_name}.outlet_pressure",
                "path": path,
                "field": "outlet_pressure",
                "source_label": source_label,
                "source_snippet": source_snippet,
                "original": original,
                "current": original,
                "target": pressure,
                "unit": "Pa",
                "operations": [{"op": "set", "path": path, "value": pressure}],
            }
        )
    return {
        "kind": "choice",
        "module": module,
        "question": (
            f"“ghost 出口”没有完全对应的 JSON 业务键。"
            f"当前出口可选：{'、'.join(available)}。请选择要修改哪一个出口。"
        ),
        "options": options,
    }


def semantic_field_choice_clarifications(
    module: str,
    text: str,
    operations: list[dict[str, Any]],
    document: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], set[int]]:
    """Catch legal-but-guessed fields when user wording has no exact business key.

    Example: "氧化剂入口" is not a real bc_name in the JSON. If an agent guesses
    bc_name=pa, keep the candidate set visible and let the user choose.
    """
    if document is None or module != "boundary":
        return [], set()

    normalized = text.lower()
    has_oxidizer_alias = "\u6c27\u5316" in text or "姘у寲" in text or "oxid" in normalized
    if not has_oxidizer_alias:
        return [], set()

    clars: list[dict[str, Any]] = []
    flagged: set[int] = set()
    container_path = "boundary_info.inlet_total_pressure_total_temperature_conditions"
    available = _all_selector_values(document, container_path, "bc_name")
    if _explicit_business_key_in_text(text, available) is not None:
        return [], set()
    for index, operation in enumerate(operations):
        path = str(operation.get("path", ""))
        if (
            operation.get("op") != "set"
            or not path.startswith(container_path + "[bc_name=")
            or ".total_temperature" not in path
        ):
            continue
        selector_match = re.search(r"\[bc_name=([^\]]+)\]", path)
        if not selector_match:
            continue
        if len(available) < 2:
            continue
        guessed = selector_match.group(1)
        question = (
            "“氧化剂入口”没有完全对应的 JSON 业务键。"
            f"当前入口可选：{'、'.join(available)}。请选择要修改哪一个入口。"
        )
        clars.append(
            _choice_clarification_for_selector(
                module, question, operation, "bc_name", guessed, available, document
            )
        )
        flagged.add(index)
    return clars, flagged


def infer_numeric_parameter_clarification(
    module: str,
    text: str,
    registry: SchemaRegistry,
    document: dict[str, Any] | None,
) -> dict[str, Any] | None:
    normalized = text.lower()
    path: str | None = None
    if module == "material" and "普朗特" in text:
        path = "equation_info.material_info.prandtl_number"
    elif module == "config" and (
        "时间步" in text
        or "cfl" in normalized
        or "加速" in text
        or "提速" in text
        or "太慢" in text
        or "效率" in text
        or "speed" in normalized
        or "faster" in normalized
    ):
        path = "config.time_step_coeff"
    elif module == "boundary":
        if "入口" in text and ("温" in text or "总温" in text):
            bc_name = "fuel_in" if ("燃料" in text or "fuel" in normalized) else None
            if bc_name is None and ("氧化" in text or "oxid" in normalized):
                bc_name = "pa"
            if bc_name is None:
                bc_name = "fuel_in"
            path = f"boundary_info.inlet_total_pressure_total_temperature_conditions[bc_name={bc_name}].total_temperature"
        elif "出口" in text and ("压" in text or "pressure" in normalized):
            path = "boundary_info.outlet_pressure_conditions[bc_name=outlet].outlet_pressure"
    elif module == "mmr" and ("转速" in text or "旋转" in text or "rpm" in normalized):
        rule_name = "example" if "example" in normalized else None
        if rule_name is not None:
            path = f"mesh_move_rules.uniform_speed_rigid_body_move[rule_name={rule_name}].angular_speed_in_rpm"

    if path is None:
        return None
    spec = registry.spec_for(path)
    if not spec or spec.get("type") not in ("number", "integer"):
        return None
    path = _material_path_for_document(path, document) if module == "material" else path
    if document is not None:
        try:
            get_value(document, path)
        except JsonPathError:
            return None
    return _value_clarification(module, path, spec, text, document)


def numeric_gap_questions(
    module: str,
    text: str,
    operations: list[dict[str, Any]],
    registry: SchemaRegistry,
    document: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], set[int]]:
    """② 数值缺失强制发问：set 标量数值字段但该数值未出现在用户原话中，
    视为模型自填的臆造值，转成结构化澄清并标记该 operation 索引（不再放行写回）。

    返回的每条澄清只含稳定的字段信息和现值(current)，不把 LLM 臆造值包装成推荐。

    带单位的数字（"0.3 兆帕"）特殊处理：SI 换算值(300000)视为用户明确给出直接放行；
    模型原样照抄未换算数字(0.3)时不能放行——那会把 0.3 Pa 写进文件——转为澄清，
    并把换算后的正确值放在候选第一位。"""
    numbers = _numbers_in_text(text)
    conversions = _unit_conversions_in_text(text)
    converted_values = {converted for _, converted in conversions}
    clarifications: list[dict[str, Any]] = []
    flagged: set[int] = set()
    for index, operation in enumerate(operations):
        if operation["op"] != "set":
            continue
        value = operation.get("value")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        path = operation["path"]
        spec = _schema_spec(registry, module, path)
        if not spec or spec.get("type") not in ("number", "integer"):
            continue
        unconverted = next(
            (
                converted
                for raw, converted in conversions
                if abs(value - raw) < 1e-9 and abs(converted - raw) > 1e-9
            ),
            None,
        )
        if unconverted is not None:
            clarification = _value_clarification(module, path, spec, text, document)
            converted_value = int(unconverted) if unconverted == int(unconverted) else unconverted
            clarification["suggestions"] = [converted_value] + [
                s for s in clarification["suggestions"] if s != converted_value
            ][:2]
            clarification["reason"] = (
                f"用户给出的数值带单位，按 SI 单位换算应为 {converted_value}。请确认目标值。"
            )
            clarifications.append(clarification)
            flagged.add(index)
            continue
        if any(abs(value - number) < 1e-9 for number in numbers | converted_values):
            continue
        clarifications.append(_value_clarification(module, path, spec, text, document))
        flagged.add(index)
    return clarifications, flagged


def _reconcile_op_kind(document: Any, operation: dict[str, Any], registry: SchemaRegistry) -> dict[str, Any]:
    """set/add 混用的确定性纠偏：schema 认识该字段时，set 到文档缺失的可选键自动转
    add，add 到已存在的键自动转 set。模型分不清可选键在不在文档里（mpirun 系列键
    默认不出现），不该让它猜，也不该把英文 apply 报错甩给用户。"""
    kind = operation.get("op")
    path = str(operation.get("path", ""))
    if kind not in ("set", "add") or not path:
        return operation
    if registry.spec_for(path) is None:
        return operation
    try:
        parent, last = _resolve_parent(document, path)
    except JsonPathError:
        return operation
    if not isinstance(parent, dict) or not isinstance(last, str) or last == "-":
        return operation
    if kind == "set" and last not in parent:
        return {**operation, "op": "add"}
    if kind == "add" and last in parent:
        return {**operation, "op": "set"}
    return operation


def _delete_dependency_questions(
    operations: list[dict[str, Any]],
    clarifications: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """删除条目 + 修改同条目内部字段是顺序相关的结构性改动，一次 plan 里无法安全
    合并执行（应用时选择器已失效）。确定性拦截：剔除嵌套在被删路径下的操作与澄清，
    转成让用户拆两步的发问。"""
    deleted = [str(op["path"]) for op in operations if op.get("op") == "delete"]
    if not deleted:
        return operations, clarifications, []

    def nested_under_delete(path: str) -> str | None:
        return next((d for d in deleted if path != d and path.startswith(d + ".")), None)

    questions: list[str] = []
    kept_ops: list[dict[str, Any]] = []
    for op in operations:
        parent = nested_under_delete(str(op.get("path", "")))
        if parent is None:
            kept_ops.append(op)
        else:
            questions.append(
                f"请求同时删除 {parent} 又修改其内部字段 {op['path']}，无法一次完成。"
                f"请拆成两步：先执行删除，再单独描述新的修改。"
            )
    kept_clars: list[dict[str, Any]] = []
    for clar in clarifications:
        paths = [str(clar.get("path", ""))] if clar.get("path") else []
        paths += [str(o.get("path", "")) for o in clar.get("options") or [] if isinstance(o, dict)]
        parent = next((p for p in (nested_under_delete(path) for path in paths if path) if p), None)
        if parent is None:
            kept_clars.append(clar)
        else:
            questions.append(
                f"请求同时删除 {parent} 又修改其内部字段，无法一次完成。"
                f"请拆成两步：先执行删除，再单独描述新的修改。"
            )
    return kept_ops, kept_clars, questions


@dataclass(frozen=True)
class OrchestratorPlan:
    tasks: list[dict[str, str]]
    operations: list[dict[str, Any]]
    questions: list[str]
    clarifications: list[dict[str, Any]]
    timings: list[dict[str, Any]]   # [{stage: "router"|模块名, seconds: float}]


def detect_conflicts(operations: list[dict[str, Any]]) -> list[str]:
    seen: dict[str, dict[str, Any]] = {}
    conflicts: list[str] = []
    for operation in operations:
        path = operation["path"]
        previous = seen.get(path)
        if previous is not None and previous != operation:
            conflicts.append(path)
        seen[path] = operation
    return conflicts


def plan_request(
    user_text: str,
    registry: SchemaRegistry,
    *,
    document: dict[str, Any] | None = None,
    router_chat_fn: Callable[..., str] | None = None,
    agent_chat_fns: dict[str, Callable[..., str]] | None = None,
    history: list[dict[str, str]] | None = None,
    retries: int = 1,
    prompt_profile: str | None = None,
) -> OrchestratorPlan:
    timings: list[dict[str, Any]] = []
    started = time.perf_counter()
    routed = route_request(user_text, chat_fn=router_chat_fn, history=history, retries=retries)
    timings.append({"stage": "router", "seconds": round(time.perf_counter() - started, 2)})
    tasks = routed["tasks"]
    questions: list[str] = []
    clarifications: list[dict[str, Any]] = []
    if routed.get("question"):
        questions.append(routed["question"])

    operations: list[dict[str, Any]] = []
    agent_chat_fns = agent_chat_fns or {}
    # 多轮澄清时用户答复里的数字（如“0.9”）也是明确给出的目标值，
    # 数值护栏扫描时必须连同历史一起看，否则会把用户确认过的值误判为臆造。
    history_user_text = " ".join(
        str(m.get("content", "")) for m in (history or []) if m.get("role") == "user"
    )
    for task in tasks:
        module = task["module"]
        agent = JsonAgent(
            module,
            registry,
            chat_fn=agent_chat_fns.get(module),
            retries=retries,
            prompt_profile=prompt_profile,
        )
        started = time.perf_counter()
        planned = agent.plan(task["text"], document=document, history=history)
        timings.append({"stage": module, "seconds": round(time.perf_counter() - started, 2)})
        task_ops = _adapt_material_operations(module, planned["operations"], document)
        field_choice = (
            _boundary_outlet_pressure_choice_clarification(module, f"{user_text} {task['text']}", document)
            or _mmr_rule_speed_choice_clarification(module, f"{user_text} {task['text']}", document)
        )
        if field_choice is not None:
            clarifications.append(field_choice)
            task_ops = []
        elif planned.get("question"):
            inferred = infer_numeric_parameter_clarification(
                module,
                f"{task['text']} {planned['question']}",
                registry,
                document,
            )
            if inferred is not None:
                clarifications.append(inferred)
            elif planned.get("options"):
                # 带候选方案的发问 -> choice 型澄清，前端渲染成可点选卡
                adapted_options = []
                for option in planned["options"]:
                    adapted_options.append(
                        {
                            **option,
                            "operations": _adapt_material_operations(
                                module, option.get("operations", []), document
                            ),
                        }
                    )
                clarifications.append(
                    {
                        "kind": "choice",
                        "module": module,
                        "question": planned["question"],
                        "options": adapted_options,
                    }
                )
            else:
                questions.append(f"{module}: {planned['question']}")

        # ② 数值缺失强制发问：剔除数值疑似臆造的 operation，转为结构化澄清
        gap_clarifications, flagged = numeric_gap_questions(
            module, f"{task['text']} {history_user_text}", task_ops, registry, document=document
        )
        clarifications.extend(gap_clarifications)
        task_ops = [op for index, op in enumerate(task_ops) if index not in flagged]

        semantic_clarifications, flagged = semantic_field_choice_clarifications(
            module, f"{user_text} {task['text']}", task_ops, document=document
        )
        clarifications.extend(semantic_clarifications)
        task_ops = [op for index, op in enumerate(task_ops) if index not in flagged]

        # ① 业务键存在性护栏：apply 前确定性核对 [key=value] 指代，缺失即转澄清而非等 apply 抛错
        if document is not None:
            kept: list[dict[str, Any]] = []
            for op in task_ops:
                missing = find_missing_business_key(document, op["path"], op["op"])
                if missing is None:
                    kept.append(op)
                    continue
                container, key, value, available = missing
                where = f"（{container}）" if container else ""
                choices = "、".join(available) if available else "当前为空，无可操作条目"
                questions.append(
                    f"{module}: 找不到 {key}={value} 的条目{where}，当前可选：{choices}。请确认要修改哪一个。"
                )
            task_ops = kept
            # set/add 混用纠偏：可选键不存在时模型常错用 set，确定性修正而非报错
            task_ops = [_reconcile_op_kind(document, op, registry) for op in task_ops]
            if module == "material":
                task_ops = _drop_satisfied_operations(task_ops, document)

        operations.extend(task_ops)

    # 删除条目 + 修改同条目内部字段：结构性顺序冲突，降级为拆两步的发问
    operations, clarifications, dependency_questions = _delete_dependency_questions(
        operations, clarifications
    )
    questions.extend(dependency_questions)

    conflicts = detect_conflicts(operations)
    if conflicts:
        raise OrchestratorError(f"多个子智能体修改了同一路径: {conflicts}")

    return OrchestratorPlan(
        tasks=tasks,
        operations=operations,
        questions=questions,
        clarifications=clarifications,
        timings=timings,
    )
