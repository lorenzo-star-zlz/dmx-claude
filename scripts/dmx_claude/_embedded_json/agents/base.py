from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from ..json_ops import JsonPathError, get_value, parse_path
from ..message_utils import merge_system_messages
from ..schema import SchemaRegistry


OP_ALIASES = {
    "set": "set",
    "update": "set",
    "replace": "set",
    "modify": "set",
    "add": "add",
    "append": "add",
    "insert": "add",
    "delete": "delete",
    "remove": "delete",
}

_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)


def _default_prompt_profile() -> str:
    explicit = os.environ.get("LLM_PROMPT_PROFILE", "").strip().lower()
    if explicit:
        return explicit
    if os.environ.get("LLM_LORA_PATH", "").strip():
        return "optimized"
    config_path = Path(__file__).resolve().parents[2] / "llm_config.local.json"
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
        active = config.get("active", "local")
        provider = config.get("providers", {}).get(active, {})
        configured = str(provider.get("prompt_profile", "")).strip().lower()
        if configured:
            return configured
        if str(provider.get("lora_path", "")).strip():
            return "optimized"
    except (OSError, TypeError, ValueError):
        pass
    return "base"


class AgentOutputError(ValueError):
    """LLM 输出无法解析为合法修改指令。上层可据此重试或要求用户澄清。"""


@dataclass(frozen=True)
class FewShot:
    user: str
    assistant: dict[str, Any]

    def as_messages(self) -> list[dict[str, str]]:
        return [
            {"role": "user", "content": self.user},
            {"role": "assistant", "content": json.dumps(self.assistant, ensure_ascii=False)},
        ]


MODULE_FEW_SHOTS: dict[str, list[FewShot]] = {
    "config": [
        FewShot("把时间步长系数改成 1.2", {"operations": [{"op": "set", "path": "config.time_step_coeff", "value": 1.2}]}),
        FewShot(
            "用 0 到 3 号共 4 张卡，每张卡跑 2 个 bundle",
            {
                "operations": [
                    {"op": "set", "path": "control.hardware_device_id_list", "value": [0, 1, 2, 3]},
                    {"op": "set", "path": "control.n_bundles_on_device", "value": [2, 2, 2, 2]},
                ]
            },
        ),
        FewShot(
            "用 4、5 号两张卡",
            {
                "operations": [
                    {"op": "set", "path": "control.hardware_device_id_list", "value": [4, 5]},
                    {"op": "set", "path": "control.n_bundles_on_device", "value": [1, 1]},
                ]
            },
        ),
        FewShot("把 g2 关了，换 DG 格式算", {"operations": [{"op": "set", "path": "config.use_g2", "value": False}]}),
        FewShot(
            "计算太慢了帮我加速一下",
            {
                "operations": [],
                "question": "已定位到用于加速的 time_step_coeff，请确认目标数值。",
            },
        ),
    ],
    "material": [
        FewShot("把普朗特数改成 0.8", {"operations": [{"op": "set", "path": "equation_info.material_info.prandtl_number", "value": 0.8}]}),
        FewShot("开启化学反应", {"operations": [{"op": "set", "path": "equation_info.material_info.enable_reaction", "value": True}]}),
        FewShot(
            "帮我把物性调合适点",
            {
                "operations": [],
                "question": "材料物性包含多项，请选择想调整哪一项（或补充目标数值）：",
                "options": [
                    {
                        "label": "普朗特数取常用值 0.72",
                        "operations": [{"op": "set", "path": "equation_info.material_info.prandtl_number", "value": 0.72}],
                    },
                    {
                        "label": "开启化学反应",
                        "operations": [{"op": "set", "path": "equation_info.material_info.enable_reaction", "value": True}],
                    },
                ],
            },
        ),
        FewShot(
            "把普朗特数调一下",
            {"operations": [], "question": "请给出普朗特数的目标数值。"},
        ),
    ],
    "mmr": [
        FewShot(
            "设置 example 规则绕 z 轴 20000rpm 旋转",
            {
                "operations": [
                    {"op": "set", "path": "mesh_move_rules.uniform_speed_rigid_body_move[rule_name=example].is_rotational", "value": True},
                    {"op": "set", "path": "mesh_move_rules.uniform_speed_rigid_body_move[rule_name=example].axis_direction", "value": [0, 0, 1]},
                    {"op": "set", "path": "mesh_move_rules.uniform_speed_rigid_body_move[rule_name=example].angular_speed_in_rpm", "value": 20000},
                ]
            },
        ),
        FewShot(
            "让网格动起来",
            {
                "operations": [],
                "question": "运动规则需要明确：作用在哪条规则(rule_name)、绕或沿哪个轴、旋转还是平移、转速或速度是多少？",
            },
        ),
    ],
    "boundary": [
        FewShot(
            "燃料入口总温改为 368K",
            {
                "operations": [
                    {
                        "op": "set",
                        "path": "boundary_info.inlet_total_pressure_total_temperature_conditions[bc_name=fuel_in].total_temperature",
                        "value": 368,
                    }
                ]
            },
        ),
        FewShot(
            "出口压力改成 101325",
            {"operations": [{"op": "set", "path": "boundary_info.outlet_pressure_conditions[bc_name=outlet].outlet_pressure", "value": 101325}]},
        ),
        FewShot(
            "把入口温度提高一点",
            {
                "operations": [],
                "question": "请给出入口总温的目标数值（K），以及是哪个入口(bc_name)。",
            },
        ),
    ],
    "soln_init": [
        FewShot("改成从 InitialField.dmh.dat 初始化", {"operations": [{"op": "set", "path": "soln_init_info.init_from_file", "value": True}, {"op": "set", "path": "soln_init_info.soln_file_name", "value": "./InitialField.dmh.dat"}]}),
        FewShot("不要从文件读初场", {"operations": [{"op": "set", "path": "soln_init_info.init_from_file", "value": False}]}),
        FewShot(
            "换个初场",
            {
                "operations": [],
                "question": "请说明是否从文件初始化：若是，请提供初场文件名；若否，请给出初始变量的目标值。",
            },
        ),
    ],
}


def build_schema_summary(registry: SchemaRegistry, module: str) -> str:
    """生成紧凑字段表；保留完整路径、类型、硬约束和短语义说明。"""
    groups: dict[str, list[str]] = {}
    for path, spec in registry.schemas[module].get("fields", {}).items():
        type_name = {
            "number": "num", "integer": "int", "boolean": "bool",
            "string": "str", "array": "arr", "object": "obj",
        }.get(spec.get("type"), spec.get("type", "any"))
        if spec.get("type") == "array" and spec.get("items"):
            item = {"number": "num", "integer": "int", "string": "str"}.get(spec["items"], spec["items"])
            type_name = f"arr<{item}>"
        constraints = [type_name]
        if "enum" in spec:
            constraints.append(f"枚举={spec['enum']}")
        if "min" in spec:
            constraints.append(f">={spec['min']}")
        if "max" in spec:
            constraints.append(f"<={spec['max']}")
        if "length" in spec:
            constraints.append(f"len={spec['length']}")
        if spec.get("item_key"):
            constraints.append(f"key={spec['item_key']}")
        description = str(spec.get("description", "")).strip().rstrip("。")
        # 字段名已足够清楚时仍保留短说明，帮助中文请求映射；限制长度避免文档段落进入 prompt。
        if len(description) > 24:
            description = description[:23].rstrip("，；;、 ") + "…"
        suffix = f"|{description}" if description else ""
        if "." in path:
            parent, leaf = path.rsplit(".", 1)
        else:
            parent, leaf = "", path
        groups.setdefault(parent, []).append(f"{leaf}|{','.join(constraints)}{suffix}")
    lines: list[str] = []
    for parent, fields in groups.items():
        lines.append(f"@{parent}" if parent else "@ROOT")
        lines.extend(fields)
    return "\n".join(lines)


def build_rule_summary(registry: SchemaRegistry, module: str) -> str:
    lines: list[str] = []
    for rule in registry.schemas[module].get("rules", []):
        description = str(rule.get("description", "")).strip().rstrip("。")
        lines.append(f"{rule.get('level', 'error')}:{description}")
    return "\n".join(lines)


def allowed_roots(registry: SchemaRegistry, module: str) -> set[str]:
    roots: set[str] = set()
    for path in registry.schemas[module].get("fields", {}):
        roots.add(path.split(".", 1)[0].split("[", 1)[0])
    roots.update(registry.schemas[module].get("legacy_roots", []))
    return roots


MODULE_EXTRA_RULES: dict[str, str] = {
    "config": (
        "GPU:改hardware_device_id_list时同步整体set n_bundles_on_device；长度一致，未给bundle则每卡1。\n"
        "MPI:同时设置use_mpirun=true、host_name_list和host_nproc_list；两数组等长；缺失键用add。"
    ),
}


OPTIMIZED_PROMPT_RULES = """决策优先级（高于上文的一般描述）：
- 最小修改：只输出用户明确要求的字段；不要顺手开启开关、补联动字段或改相关参数，除非不补就违反上文列出的 error 级硬规则。
- 用户给出完整路径、键、数值或数组时逐字遵从，不改写数值精度，不把明确请求变成澄清。
- 字段表中的 @父路径就是完整根路径：@control 下字段必须写 control.*，绝不能因当前模块名为 config 而写成 config.control.* 或 config.monitor_*。
- 用户直接说“将 完整路径 设置为 值”时执行手术式单字段 set：方括号内的值（包括 mmr_name 等名字）也是字面业务键；不要增加开关或联动操作。
- set/delete 只能针对实例中已有业务键；add 恰好用于创建不存在的新业务键，不能因新键不在实例列表而澄清。
- add 业务键数组时，path 必须写成 [业务键=值]，不要写 [-]；value 必须是完整对象并包含业务键。
- 新增对象必须有用户明确给出的业务键和业务关键字段；无法从当前实例可靠继承的必要信息必须澄清，严禁按名称猜 ID 或编造候选值。
- 澄清时问题应短且只询问缺失信息；没有可靠、可执行的候选就不要输出 options。
- “旋转”必须 set is_rotational=true；“平移”必须 set is_rotational=false，并设置完整 translational_velocity。
- “均匀初场”涉及位置数组 initial_variables；用户没给完整数组及变量顺序时必须澄清，绝不能套用标准大气等猜测值。
- mass_frac 严格遵守当前实例的组分数和已有数组长度；不存在跨 case 通用的默认组分向量。"""


SUZHOU_REAL_CONFIG_RULES = """Suzhou 真实配置约束（来自 63 个去重 JSON）：
- control.solver_signature 是字符串数组，不是裸字符串；通常 1 项，也可能含第 2 个功能标记。修改时整体 set 并保留用户未要求删除的元素。
- 同一 solver_signature 也可能对应不同 initial_variables/mass_frac 长度，不能只凭签名名称猜组分数；优先采用当前实例的实际数组长度。
- 远场 mass_frac 在真实 case 中可能不存在，也可能为 15 项；不得固定补六项。字段缺失表示该 case 不使用显式组分，不能擅自 add。
- alpha 随几何和入口方向变化，真实值包含轴向、反向和倾斜方向；不得跨 case 套用 [1,0,0]。
- bc_id_list 是网格业务标识，不能从 bc_name 尾号推导。新增边界未给 ID 时必须 question 澄清。
- 修改已有边界时只 set 用户指定的叶子字段，保留该对象当前结构；不要用其他 case 的完整对象覆盖。"""


OPTIMIZED_FEW_SHOTS: dict[str, list[FewShot]] = {
    # These examples are taken from the training split, not validation/test. They
    # make the add-record convention explicit without leaking evaluation labels.
    "boundary": [
        FewShot(
            "新增出口 outlet3，边界编号23，压力设为95000Pa",
            {"operations": [{"op": "add", "path": "boundary_info.outlet_pressure_conditions[bc_name=outlet3]", "value": {"bc_id_list": [23], "bc_name": "outlet3", "outlet_pressure": 95000, "use_grid_speed": False}}]},
        ),
        FewShot(
            "增加远场 far3，马赫数0.5，静压90000Pa，静温270K",
            {"operations": [{"op": "add", "path": "boundary_info.far_field_conditions[bc_name=far3]", "value": {"alpha": [1, 0, 0], "bc_id_list": [43], "bc_name": "far3", "mach_inf": 0.5, "mass_frac": [1, 0, 0, 0, 0, 0], "pres_inf": 90000, "temp_inf": 270}}]},
        ),
        FewShot(
            "新增速度入口 velocity_in3，速度5m/s，温度290K",
            {"operations": [{"op": "add", "path": "boundary_info.inlet_velocity_conditions[bc_name=velocity_in3]", "value": {"alpha": [1, 0, 0], "bc_id_list": [63], "bc_name": "velocity_in3", "optional_enable_adaptive_velocity_correction": False, "optional_pressure_difference": 0, "temperature": 290, "use_grid_speed": False, "velocity": 5}}]},
        ),
    ],
}


def optimized_few_shot_messages(module: str) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    for shot in OPTIMIZED_FEW_SHOTS.get(module, []):
        messages.extend(shot.as_messages())
    return messages


def build_system_prompt(registry: SchemaRegistry, module: str) -> str:
    extra = MODULE_EXTRA_RULES.get(module, "")
    rule_summary = build_rule_summary(registry, module)
    extra_section = chr(10) + "关键联动:\n" + extra if extra else ""
    return f"""DMX JSON修改助手；仅处理{module}模块。只输出JSON，不要解释或代码块。
输出={{"operations":[{{"op":"set|add|delete","path":"完整路径","value":值}}]}}
协议:
- set=改已有字段；add=加缺失字段/数组条目；delete不带value。
- 路径用点号；数组按业务键定位如[bc_name=outlet]，追加可用[-]。
- 位置数组(n_bundles_on_device、hardware_device_id_list、mass_frac、initial_variables等)必须整体set。
- 信息不足不猜：{{"operations":[],"question":"澄清问题","options":[{{"label":"候选说明","operations":[...]}}]}}；候选须含可独立执行的具体操作，宜2-3个，无可靠候选可省略。
- 跨模块请求返回operations:[]和question。
- 数值写SI单位：压力Pa、温度K、长度m、转速rpm；MPa/kPa/bar/℃等先换算。
字段表：@后是父路径，其下每行=子字段|类型,约束|短说明；完整路径=父路径.子字段（@ROOT除外）。
{build_schema_summary(registry, module)}
模块校验规则:
{rule_summary or '无额外规则'}{extra_section}"""


def build_instance_context(registry: SchemaRegistry, module: str, document: dict[str, Any]) -> str:
    """从当前实例文档提取本模块的真实业务键和位置数组现状，注入 prompt。

    模型看不到文档，业务键（bc_name/rule_name）本来只能靠猜；把实例里真实存在的
    条目喂进去，业务键就从"臆造"变成"选择"，位置数组也知道当前长度/取值。
    schema 里带 item_key 的数组视为业务键容器，其余标量数组视为位置数组。
    """
    if not document:
        return ""
    lines: list[str] = []
    for path, spec in registry.schemas[module].get("fields", {}).items():
        if "[]" in path or spec.get("type") != "array":
            continue
        try:
            value = get_value(document, path)
        except JsonPathError:
            continue
        if not isinstance(value, list):
            continue
        item_key = spec.get("item_key")
        if item_key:
            objects = [item for item in value if isinstance(item, dict)]
            keys = [str(item[item_key]) for item in objects if item.get(item_key) is not None]
            line = f"{path}|{item_key}={keys}" if keys else f"{path}|空"
            if objects:
                # Real cases frequently differ in optional fields. Expose the
                # current object's shape/array lengths instead of inventing a
                # global template from one synthetic example.
                common_fields = set(objects[0])
                for item in objects[1:]:
                    common_fields.intersection_update(item)
                line += f"|当前共有字段={sorted(common_fields)}"
                array_lengths: dict[str, list[int]] = {}
                for item in objects:
                    for field, field_value in item.items():
                        if isinstance(field_value, list):
                            array_lengths.setdefault(field, []).append(len(field_value))
                if array_lengths:
                    compact = {field: sorted(set(lengths)) for field, lengths in array_lengths.items()}
                    line += f"|数组长度={compact}"
            lines.append(line)
        elif all(not isinstance(x, (dict, list)) for x in value):
            shown = value if len(value) <= 12 else f"长度 {len(value)}"
            lines.append(f"{path}|值={shown}|位置数组整体set")
    if not lines:
        return ""
    return "实例约束：只能操作下列真实业务键；目标不存在则question澄清，禁止臆造。\n" + "\n".join(lines)


def few_shot_messages(module: str) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    for shot in MODULE_FEW_SHOTS.get(module, []):
        messages.extend(shot.as_messages())
    return messages


def _normalize_operations(operations: Any, roots: set[str]) -> list[dict[str, Any]]:
    """op 别名归一、路径语法与模块边界校验；options 里的候选操作复用同一套规则。"""
    if not isinstance(operations, list):
        raise AgentOutputError("operations 必须是数组")
    normalized: list[dict[str, Any]] = []
    for op in operations:
        if not isinstance(op, dict):
            raise AgentOutputError(f"operation 应为对象: {op!r}")
        op_name = OP_ALIASES.get(str(op.get("op", "")).lower())
        if op_name is None:
            raise AgentOutputError(f"不支持的 op: {op.get('op')!r}")
        path = op.get("path", "")
        try:
            parse_path(path)
        except JsonPathError as exc:
            raise AgentOutputError(f"路径语法错误 {path!r}: {exc}") from exc
        root = path.split(".", 1)[0].split("[", 1)[0]
        if root not in roots:
            raise AgentOutputError(f"路径 {path!r} 超出本模块允许范围 {sorted(roots)}")
        if op_name in ("set", "add") and "value" not in op:
            raise AgentOutputError(f"op={op_name} 缺少 value: {path}")
        item: dict[str, Any] = {"op": op_name, "path": path}
        if "value" in op:
            item["value"] = op["value"]
        normalized.append(item)
    return normalized


def parse_agent_output(raw: str, registry: SchemaRegistry, module: str) -> dict[str, Any]:
    """解析并规范化 LLM 输出：剥代码块、op 别名归一、路径语法与模块边界校验。"""
    match = _JSON_BLOCK_RE.search(raw)
    if match is None:
        raise AgentOutputError(f"输出中找不到 JSON 对象: {raw[:200]!r}")
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        raise AgentOutputError(f"JSON 解析失败: {exc}") from exc

    if not isinstance(data.get("operations"), list):
        raise AgentOutputError("输出缺少 operations 数组")

    roots = allowed_roots(registry, module)
    result: dict[str, Any] = {"operations": _normalize_operations(data["operations"], roots)}
    if data.get("question"):
        result["question"] = str(data["question"])

    # 澄清候选方案：每个选项 = 说明 + 可直接执行的 operations，坏选项跳过而非整体失败
    raw_options = data.get("options")
    if isinstance(raw_options, list):
        options: list[dict[str, Any]] = []
        for option in raw_options:
            if not isinstance(option, dict) or not option.get("label"):
                continue
            try:
                ops = _normalize_operations(option.get("operations", []), roots)
            except AgentOutputError:
                continue
            if ops:
                options.append({"label": str(option["label"]), "operations": ops})
        if options:
            result["options"] = options
    return result


class JsonAgent:
    def __init__(
        self,
        module: str,
        registry: SchemaRegistry,
        *,
        chat_fn: Callable[..., str] | None = None,
        retries: int = 1,
        prompt_profile: str | None = None,
    ) -> None:
        if module not in registry.schemas:
            raise ValueError(f"unknown module {module!r}; available modules: {sorted(registry.schemas)}")
        self.module = module
        self.registry = registry
        self.chat_fn = chat_fn
        self.retries = retries
        self.prompt_profile = (prompt_profile or _default_prompt_profile()).strip().lower()
        if self.prompt_profile not in {"base", "finetuned", "optimized", "suzhou"}:
            raise ValueError("prompt_profile must be 'base', 'finetuned', 'optimized', or 'suzhou'")

    def plan(
        self,
        user_text: str,
        document: dict[str, Any] | None = None,
        history: list[dict[str, str]] | None = None,
    ) -> dict[str, Any]:
        if self.chat_fn is None:
            raise RuntimeError("DMX-Claude 内置配置引擎未配置 chat_fn")
        else:
            chat_fn = self.chat_fn

        messages = [{"role": "system", "content": build_system_prompt(self.registry, self.module)}]
        context = build_instance_context(self.registry, self.module, document) if document else ""
        if context:
            messages.append({"role": "system", "content": context})
        if self.prompt_profile in {"optimized", "suzhou"}:
            messages.append({"role": "system", "content": OPTIMIZED_PROMPT_RULES})
        if self.prompt_profile == "suzhou":
            messages.append({"role": "system", "content": SUZHOU_REAL_CONFIG_RULES})
        # The LoRA was trained on system + instance context + user only. Keep the
        # original few-shot examples for base/cloud models, but omit them for the
        # finetuned profile so deployment exactly matches the training prompt.
        if self.prompt_profile == "base":
            messages.extend(few_shot_messages(self.module))
        elif self.prompt_profile == "optimized":
            messages.extend(optimized_few_shot_messages(self.module))
        if history:
            messages.extend(history)
            # 多轮澄清回路：模型有概率无视历史答复再次发问，这里显式压住。
            messages.append({
                "role": "system",
                "content": "以上对话中用户已作出的答复（数值、选项等）视为明确给定，"
                           "请据此直接输出 operations，不得就同一问题重复发问。",
            })
        messages.append({"role": "user", "content": user_text})
        messages = merge_system_messages(messages)
        last_error: Exception | None = None
        for _ in range(self.retries + 1):
            raw = chat_fn(messages, temperature=0.2, response_format={"type": "json_object"})
            try:
                return parse_agent_output(raw, self.registry, self.module)
            except AgentOutputError as exc:
                last_error = exc
                messages.append({"role": "assistant", "content": raw})
                messages.append({"role": "user", "content": f"上一次输出不合法（{exc}），请重新只输出合法 JSON。"})
        raise AgentOutputError(f"重试后仍无法得到合法指令: {last_error}")
