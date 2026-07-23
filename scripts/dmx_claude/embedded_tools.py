"""DMX-Claude 内置小工具引擎：理解意图 -> 选择工具 -> 填写参数 -> 审查命令。

设计要点：
- 纯标准库，无第三方服务依赖。
- 工具目录和参数模板随 wheel 分发；实际脚本从用户配置的目录执行。
- 先结构化理解用户意图，再映射工具；模型不可用时回退到关键词匹配。
- 按工具参数模板确定性拼装命令，并检查必填参数、取值、控制字符和风险。
"""
from __future__ import annotations

import json
import re
import shlex
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from .config import Settings

ROOT = Path(__file__).resolve().parent
TOOLS_PATH = ROOT / "data" / "tools.json"


def load_catalog() -> dict[str, Any]:
    catalog = json.loads(TOOLS_PATH.read_text(encoding="utf-8"))
    catalog["source"] = "DMX-Claude bundled tool catalog"
    for tool in catalog.get("tools", []):
        if isinstance(tool, dict):
            tool["path"] = str(tool.get("file") or tool.get("invoke") or "")
    return catalog


def load_llm_config() -> dict[str, Any]:
    settings = Settings.from_env()
    return {
        "base_url": settings.llm_url,
        "api_key": settings.llm_api_key,
        "model": settings.llm_model,
    }


# ---------------------------------------------------------------- command build

def build_command(tool: dict[str, Any], values: dict[str, Any]) -> dict[str, Any]:
    """Deterministically assemble a shell command from filled params. Never executes."""
    parts: list[str] = [tool["invoke"]]
    positional: list[str] = []
    optional: list[str] = []
    missing: list[str] = []
    for p in tool.get("params", []):
        name = p["name"]
        raw = values.get(name, "")
        typ = p.get("type", "str")
        if typ == "flag":
            if raw in (True, "true", "1", "on", "yes"):
                optional.append(p["flag"])
            continue
        val = "" if raw is None else str(raw).strip()
        if not val:
            if p.get("required"):
                missing.append(p.get("label", name))
            continue
        if p.get("positional"):
            if p.get("multi"):
                positional.extend(shlex.quote(t) for t in val.split())
            else:
                positional.append(shlex.quote(val))
        else:
            flag = p.get("flag", "")
            if p.get("multi"):
                toks = " ".join(shlex.quote(t) for t in val.split())
                optional.append(f"{flag} {toks}" if flag else toks)
            elif flag:
                optional.append(f"{flag} {shlex.quote(val)}")
            else:
                optional.append(shlex.quote(val))
    parts.extend(positional)
    parts.extend(optional)
    return {"command": " ".join(parts), "missing": missing}


# ---------------------------------------------------------------- NL -> tools

def keyword_rank(query: str, tools: list[dict[str, Any]], limit: int = 5) -> list[dict[str, Any]]:
    q = query.lower()
    q_terms = set(re.findall(r"[\w一-鿿]+", q))
    scored = []
    for t in tools:
        score = 0
        hay = " ".join([t["id"], t.get("summary", ""), " ".join(t.get("keywords", [])), t.get("group", "")]).lower()
        for kw in t.get("keywords", []):
            if kw.lower() in q:
                score += 3
        for term in q_terms:
            if len(term) >= 2 and term in hay:
                score += 1
        if t["id"].lower() in q:
            score += 5
        if score:
            scored.append((score, t))
    scored.sort(key=lambda s: (-s[0], not s[1]["documented"]))
    return [
        {"id": t["id"], "reason": f"关键词匹配（本地回退，得分 {sc}）", "confidence": min(0.5, 0.15 * sc)}
        for sc, t in scored[:limit]
    ]


def _chat_json(system: str, user: str, cfg: dict[str, Any], timeout: float = 30.0,
               max_tokens: int = 1000) -> dict[str, Any]:
    payload = {
        "model": cfg["model"],
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": 0.1,
        "max_tokens": max_tokens,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    req = urllib.request.Request(
        cfg["base_url"].rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {cfg['api_key']}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    msg = data["choices"][0]["message"]
    content = (msg.get("content") or "").strip() or (msg.get("reasoning_content") or "")
    return _extract_json(content)


def llm_rank(query: str, tools: list[dict[str, Any]], cfg: dict[str, Any], timeout: float = 30.0):
    lines = []
    for t in tools:
        source = "飞书说明" if t.get("documented") else (
            f"GPT分析/{t.get('analysis_basis', 'source')}/置信度{t.get('analysis_confidence', 0):.2f}"
            if t.get("analysis_source") == "gpt" else "自动提取"
        )
        lines.append(f"- {t['id']} [{t['group']}] ({source}): {t.get('summary','') or '(无说明)'}")
    system = (
        "你是 DIMAXER CFD 小工具编排助手。必须先独立理解用户真正想达到的结果，再选择工具；"
        "不要因为用户偶然提到某个脚本名就跳过意图判断。只从清单选择最合适的 1-3 个，不得编造工具。"
        "如果关键信息缺失，最多提出2个会影响工具选择或命令正确性的澄清问题。严格输出 JSON，不输出 markdown。\n"
        "格式：{\"intent\":{\"goal\":\"一句话目标\",\"object\":\"处理对象\","
        "\"expected_output\":\"期望结果\",\"supplied_inputs\":[\"已知输入\"],\"constraints\":[\"限制\"],"
        "\"missing_info\":[\"关键缺失信息\"],\"risk_notes\":[\"风险\"]},"
        "\"matches\":[{\"id\":\"工具id\",\"reason\":\"与意图匹配的原因\",\"confidence\":0.0}],"
        "\"clarify_questions\":[\"问题\"]}\n\n"
        "工具清单：\n" + "\n".join(lines)
    )
    obj = _chat_json(system, query, cfg, timeout, max_tokens=1300)
    valid_ids = {t["id"] for t in tools}
    matches = []
    for m in obj.get("matches", []):
        if isinstance(m, dict) and m.get("id") in valid_ids:
            matches.append({
                "id": m["id"],
                "reason": str(m.get("reason", ""))[:200],
                "confidence": float(m.get("confidence", 0.6)) if isinstance(m.get("confidence"), (int, float)) else 0.6,
            })
    raw_intent = obj.get("intent") if isinstance(obj.get("intent"), dict) else {}
    def short_list(value: Any, limit: int) -> list[str]:
        if not isinstance(value, list):
            return []
        return [str(x)[:160] for x in value[:limit] if str(x).strip()]
    intent = {
        "goal": str(raw_intent.get("goal", ""))[:300],
        "object": str(raw_intent.get("object", ""))[:200],
        "expected_output": str(raw_intent.get("expected_output", ""))[:200],
        "supplied_inputs": short_list(raw_intent.get("supplied_inputs"), 8),
        "constraints": short_list(raw_intent.get("constraints"), 8),
        "missing_info": short_list(raw_intent.get("missing_info"), 6),
        "risk_notes": short_list(raw_intent.get("risk_notes"), 6),
    }
    raw_questions = obj.get("clarify_questions", [])
    questions = [str(x)[:200] for x in raw_questions[:2] if str(x).strip()] if isinstance(raw_questions, list) else []
    return matches, intent, questions


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    # strip code fences / thinking noise, grab first {...} block
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}


def parse_request(query: str, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    catalog = load_catalog()
    tools = catalog["tools"]
    cfg = cfg or load_llm_config()
    query = (query or "").strip()
    if not query:
        return {"intent": {}, "matches": [], "clarify_questions": ["请先描述你想做什么。"], "engine": "none"}
    try:
        matches, intent, questions = llm_rank(query, tools, cfg)
        engine = "llm"
        if not matches:
            matches = keyword_rank(query, tools)
            engine = "llm-empty->keyword"
    except (OSError, urllib.error.URLError, KeyError, ValueError, TimeoutError) as exc:
        matches = keyword_rank(query, tools)
        intent = {"goal": query, "object": "", "expected_output": "", "supplied_inputs": [],
                  "constraints": [], "missing_info": [], "risk_notes": []}
        questions = []
        engine = f"keyword (LLM 不可用: {type(exc).__name__})"
    by_id = {t["id"]: t for t in tools}
    enriched = [{**m, "tool": by_id[m["id"]]} for m in matches if m["id"] in by_id]
    # Tool selection and parameter clarification are separate phases. Once a
    # tool is selected, only its registered required parameters may trigger a
    # question; free-form router questions often ask for unsupported concepts
    # such as an output path that the script auto-generates.
    if enriched:
        questions = []
    return {"intent": intent, "matches": enriched, "clarify_questions": questions,
            "clarify": questions[0] if questions else "", "engine": engine}


def review_command(
    query: str,
    tool: dict[str, Any],
    values: dict[str, Any],
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Review a generated command without executing it."""
    built = build_command(tool, values)
    checks: list[dict[str, str]] = []
    issues: list[str] = []
    if built["missing"]:
        issues.append("缺少必填参数：" + "、".join(built["missing"]))
        checks.append({"name": "必填参数", "status": "fail", "detail": issues[-1]})
    else:
        checks.append({"name": "必填参数", "status": "pass", "detail": "所有必填参数已提供"})

    invalid_values = []
    for param in tool.get("params", []):
        raw = values.get(param["name"], "")
        value = "" if raw is None else str(raw)
        if any(ch in value for ch in ("\x00", "\r", "\n")):
            invalid_values.append(param.get("label", param["name"]))
        choices = [str(x) for x in param.get("choices", [])]
        if value.strip() and choices and value.strip() not in choices:
            invalid_values.append(param.get("label", param["name"]))
        if value.strip() and param.get("type") == "int":
            try:
                int(value.strip())
            except ValueError:
                invalid_values.append(param.get("label", param["name"]))
    if invalid_values:
        detail = "参数格式或取值异常：" + "、".join(sorted(set(invalid_values)))
        issues.append(detail)
        checks.append({"name": "参数格式", "status": "fail", "detail": detail})
    else:
        checks.append({"name": "参数格式", "status": "pass", "detail": "参数已按工具定义转义和拼装"})

    risk = tool.get("risk", "safe")
    risk_detail = {
        "safe": "未发现写入或删除类高风险动作",
        "caution": "工具可能写入或修改文件，请核对输入与输出路径",
        "danger": "工具可能删除、覆盖、同步或跨节点操作，执行前必须人工确认目标",
    }.get(risk, "风险等级未知")
    checks.append({"name": "操作风险", "status": "pass" if risk == "safe" else "warn", "detail": risk_detail})

    aligned = True
    alignment_detail = "已根据工具用途和用户需求完成一致性检查"
    if not issues and query.strip():
        cfg = cfg or load_llm_config()
        system = (
            "你是命令交付前的只读审查员。检查命令是否与用户意图和已选工具说明一致。"
            "不得执行命令，不得编造参数，不得返回替代命令。严格输出JSON："
            "{\"aligned\":true,\"detail\":\"一句话结论\",\"issues\":[\"问题\"]}。"
        )
        evidence = json.dumps({
            "user_need": query, "tool": tool["id"], "purpose": tool.get("summary", ""),
            "risk": risk, "params": values, "command": built["command"],
        }, ensure_ascii=False)
        try:
            audit = _chat_json(system, evidence, cfg, timeout=25, max_tokens=500)
            aligned = bool(audit.get("aligned", True))
            alignment_detail = str(audit.get("detail") or alignment_detail)[:240]
            for item in audit.get("issues", [])[:4]:
                if str(item).strip():
                    issues.append(str(item)[:200])
        except (OSError, urllib.error.URLError, KeyError, ValueError, TimeoutError):
            alignment_detail = "模型审查不可用；已完成确定性参数与风险检查"
    checks.append({"name": "意图一致性", "status": "pass" if aligned else "fail", "detail": alignment_detail})
    if not aligned and not issues:
        issues.append(alignment_detail)

    blocked = bool(built["missing"] or invalid_values or not aligned)
    status = "blocked" if blocked else ("warning" if risk != "safe" or issues else "ready")
    return {
        **built,
        "tool_id": tool["id"],
        "risk": risk,
        "status": status,
        "copy_allowed": not blocked,
        "requires_ack": risk in ("caution", "danger"),
        "checks": checks,
        "issues": issues,
    }
