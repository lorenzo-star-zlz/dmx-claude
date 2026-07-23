from __future__ import annotations

from enum import Enum


class Intent(str, Enum):
    STATUS = "status"
    CONFIG = "config"
    TOOL = "tool"
    MIXED = "mixed"
    UNKNOWN = "unknown"


CONFIG_TERMS = {
    "json", "配置", "参数", "边界", "入口", "出口", "温度", "压力", "时间步", "gpu",
    "初场", "物性", "材料", "mmr", "卡号", "求解器",
}
TOOL_TERMS = {
    "脚本", "工具", "命令", "后处理", "监控", "清理", "转换", "vtu", "pvd", "进程",
    "显存", "同步", "下载", "统计", "日志",
}
TOOL_ANCHORS = {"脚本", "工具", "命令"}
MUTATION_TERMS = {"改", "修改", "设置", "调整", "替换", "新增", "删除", "写入"}


def classify(text: str) -> Intent:
    value = text.strip().lower()
    if value in {"status", "/status", "状态", "服务状态"}:
        return Intent.STATUS
    for prefix, intent in (("/config ", Intent.CONFIG), ("/tool ", Intent.TOOL)):
        if value.startswith(prefix):
            return intent
    config = any(term in value for term in CONFIG_TERMS)
    tool = any(term in value for term in TOOL_TERMS)
    # “GPU” can refer to control.hardware_device_id_list or a monitoring script.
    # An explicit tool noun wins unless the user also used a mutation verb.
    if tool and any(term in value for term in TOOL_ANCHORS) and not any(
        term in value for term in MUTATION_TERMS
    ):
        return Intent.TOOL
    if config and tool:
        return Intent.MIXED
    if config:
        return Intent.CONFIG
    if tool:
        return Intent.TOOL
    return Intent.UNKNOWN


def strip_prefix(text: str) -> str:
    value = text.strip()
    lowered = value.lower()
    for prefix in ("/config ", "/tool "):
        if lowered.startswith(prefix):
            return value[len(prefix):].strip()
    return value
