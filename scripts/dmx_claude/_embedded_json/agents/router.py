from __future__ import annotations

import json
import re
from typing import Any, Callable

from ..message_utils import merge_system_messages

MODULES = {"config", "material", "mmr", "boundary", "soln_init"}
_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)

_MATERIAL_KEYWORDS = (
    "普朗特", "prandtl", "化学反应", "reaction", "粘度", "黏度", "比热比",
    "气体常数", "sutherland", "状态方程", "点火温度", "通量混合", "迎风系数",
    "primitive_constrains", "固体密度", "固体比热", "固体导热",
)
_NON_MATERIAL_KEYWORDS = (
    "入口", "出口", "边界", "远场", "壁面", "bc_name",
    "时间步", "显卡", "gpu", "mpi", "网格文件", "求解时间",
    "旋转", "平移", "转速", "rpm", "运动规则",
    "初场", "初始化", "初始变量", "soln_file",
)


def _deterministic_material_route(user_text: str) -> dict[str, Any] | None:
    """显式且仅涉及材料参数时直接路由，消除小模型对基础领域词的随机误判。"""
    lowered = user_text.lower()
    if any(keyword in lowered for keyword in _MATERIAL_KEYWORDS) and not any(
        keyword in lowered for keyword in _NON_MATERIAL_KEYWORDS
    ):
        return {"tasks": [{"module": "material", "text": user_text}]}
    return None


class RouterOutputError(ValueError):
    """Router 输出无法解析为合法任务列表。"""


def build_router_prompt() -> str:
    return """你是 DMX 求解器 JSON 配置修改路由器。把用户的一句话拆成一个或多个模块任务。

模块说明：
- config: 通用求解器设置、control 运行控制、mesh_info、stab_info、IBM/turb_model 开关参数。
- material: equation_info.material_info 下的材料物性，以及 equation_info 下的通量格式、primitive_constrains、固体材料属性。
- mmr: mesh_move_rules 和 dynamic_ibm_info 中的运动规则、旋转/平移、solid_group。
- boundary: boundary_info 下的远场、入口、出口、壁面、对称边界条件。
- soln_init: soln_init_info 和 gui_zonal_condition_list 初场相关字段。

输出严格 JSON，不要解释：
{"tasks": [{"module": "config", "text": "把时间步长系数改成 1.2"}]}

规则：
1. module 只能是 config/material/mmr/boundary/soln_init。
2. 一句话涉及多个模块时拆成多条 task，每条 text 只保留该模块相关内容。
3. 用户请求含糊但能判断模块，也照样路由到对应模块，让子智能体澄清。
4. 完全无法判断模块时返回 {"tasks": [], "question": "需要用户补充的信息"}。"""


def parse_router_output(raw: str) -> dict[str, Any]:
    match = _JSON_BLOCK_RE.search(raw)
    if match is None:
        raise RouterOutputError(f"输出中找不到 JSON 对象: {raw[:200]!r}")
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        raise RouterOutputError(f"JSON 解析失败: {exc}") from exc

    tasks = data.get("tasks")
    if not isinstance(tasks, list):
        raise RouterOutputError("输出缺少 tasks 数组")

    normalized: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for task in tasks:
        if not isinstance(task, dict):
            raise RouterOutputError(f"task 应为对象: {task!r}")
        module = str(task.get("module", "")).strip()
        text = str(task.get("text", "")).strip()
        if module not in MODULES:
            raise RouterOutputError(f"未知模块 {module!r}")
        if not text:
            raise RouterOutputError(f"task 缺少 text: {task!r}")
        key = (module, text)
        if key not in seen:
            normalized.append({"module": module, "text": text})
            seen.add(key)

    result: dict[str, Any] = {"tasks": normalized}
    if data.get("question"):
        result["question"] = str(data["question"])
    return result


def route_request(
    user_text: str,
    *,
    chat_fn: Callable[..., str] | None = None,
    history: list[dict[str, str]] | None = None,
    retries: int = 1,
) -> dict[str, Any]:
    if chat_fn is None:
        deterministic = _deterministic_material_route(user_text)
        if deterministic is not None:
            return deterministic
    if chat_fn is None:
        raise RuntimeError("DMX-Claude 内置配置引擎未配置 chat_fn")

    messages = [
        {"role": "system", "content": build_router_prompt()},
        {"role": "user", "content": "把时间步长系数改成 1.2"},
        {"role": "assistant", "content": json.dumps({"tasks": [{"module": "config", "text": "把时间步长系数改成 1.2"}]}, ensure_ascii=False)},
        {"role": "user", "content": "燃料入口总温改为 368K，同时用 4、5 号两张卡"},
        {
            "role": "assistant",
            "content": json.dumps(
                {
                    "tasks": [
                        {"module": "boundary", "text": "燃料入口总温改为 368K"},
                        {"module": "config", "text": "用 4、5 号两张卡"},
                    ]
                },
                ensure_ascii=False,
            ),
        },
        {"role": "user", "content": "把普朗特数改为 0.72，并开启化学反应"},
        {
            "role": "assistant",
            "content": json.dumps(
                {"tasks": [{"module": "material", "text": "把普朗特数改为 0.72，并开启化学反应"}]},
                ensure_ascii=False,
            ),
        },
    ]
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": user_text})
    messages = merge_system_messages(messages)

    last_error: Exception | None = None
    for _ in range(retries + 1):
        raw = chat_fn(messages, temperature=0.1, response_format={"type": "json_object"})
        try:
            return parse_router_output(raw)
        except RouterOutputError as exc:
            last_error = exc
            messages.append({"role": "assistant", "content": raw})
            messages.append({"role": "user", "content": f"上一次输出不合法（{exc}），请重新只输出合法 JSON。"})
    raise RouterOutputError(f"重试后仍无法得到合法路由: {last_error}")
