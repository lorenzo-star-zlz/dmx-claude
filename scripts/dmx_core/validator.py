from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .schema import SchemaRegistry, ValidationIssue


# 已知签名的权威组分数（命名不规则或需覆盖推断时用）。
SPECIES_BY_SOLVER = {
    "navier_stokes_multi_species.k1.ideal_gas_edm_model_sk6": 6,
    "navier_stokes_multi_species.k3.ideal_gas_edm_model_sk6": 6,
    "navier_stokes_multi_species.k3.ideal_gas_mul_sk15": 15,
}

_SK_SUFFIX_RE = re.compile(r"sk(\d+)")


def infer_species_count(document: dict[str, Any]) -> int | None:
    """从当前实例推断组分数，而不是只认死表，这样新的多组分签名也能被校验。

    优先查权威表；表里没有时解析 solver_signature 的 skN 后缀（sk6->6, sk15->15）；
    单组分/不可压等无 skN 的签名返回 None，相关跨字段规则自动跳过、不误报。
    """
    raw_signature = document.get("control", {}).get("solver_signature")
    signatures = raw_signature if isinstance(raw_signature, list) else [raw_signature]
    for signature in signatures:
        if not isinstance(signature, str):
            continue
        if signature in SPECIES_BY_SOLVER:
            return SPECIES_BY_SOLVER[signature]
        match = _SK_SUFFIX_RE.search(signature)
        if match:
            return int(match.group(1))
    return None


@dataclass(frozen=True)
class ValidationReport:
    errors: list[ValidationIssue]
    warnings: list[ValidationIssue]

    @property
    def ok(self) -> bool:
        return not self.errors


def validate_document(document: dict[str, Any], registry: SchemaRegistry) -> ValidationReport:
    issues: list[ValidationIssue] = []
    _walk(document, "", registry, issues)
    issues.extend(_validate_cross_rules(document))
    return ValidationReport(
        errors=[issue for issue in issues if issue.level == "error"],
        warnings=[issue for issue in issues if issue.level == "warning"],
    )


def _walk(node: Any, path: str, registry: SchemaRegistry, issues: list[ValidationIssue]) -> None:
    """递归遍历整个文档：有 spec 的字段做校验，没有覆盖的键给未知字段警告。"""
    if isinstance(node, dict):
        for key, value in node.items():
            child_path = f"{path}.{key}" if path else key
            spec = registry.spec_for(child_path)
            if spec is not None:
                issues.extend(registry.validate_field(child_path, value))
            if isinstance(value, dict) or _is_list_of_containers(value):
                if spec is None and not registry.covers_prefix(child_path):
                    issues.append(ValidationIssue("warning", child_path, "schema 中未定义该字段，请检查拼写或求解器版本"))
                    continue
                _walk(value, child_path, registry, issues)
            elif spec is None:
                issues.append(ValidationIssue("warning", child_path, "schema 中未定义该字段，请检查拼写或求解器版本"))
    elif isinstance(node, list):
        for index, item in enumerate(node):
            if isinstance(item, (dict, list)):
                _walk(item, f"{path}[{index}]", registry, issues)


def _is_list_of_containers(value: Any) -> bool:
    return isinstance(value, list) and any(isinstance(item, dict) for item in value)


def _validate_cross_rules(document: dict[str, Any]) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    control = document.get("control", {})
    config = document.get("config", {})
    soln_init = document.get("soln_init_info", {})

    if config.get("enable_customise_fr_alpha") is True:
        issues.append(ValidationIssue("warning", "config.use_g2", "enable_customise_fr_alpha=true 时 use_g2 会被覆盖"))
    elif "customise_fr_alpha" in config and config.get("customise_fr_alpha") != 0.75:
        issues.append(ValidationIssue("warning", "config.customise_fr_alpha", "enable_customise_fr_alpha=false 时该值不会生效，如需启用请同时打开开关"))

    if not control.get("use_mpirun", False):
        bundles = control.get("n_bundles_on_device")
        devices = control.get("hardware_device_id_list")
        if isinstance(bundles, list) and isinstance(devices, list) and len(bundles) != len(devices):
            issues.append(ValidationIssue("error", "control.n_bundles_on_device", "单机模式下 bundle 数组长度应与 GPU id 数组一致"))
    else:
        hosts = control.get("mpirun_host_name_list", [])
        nprocs = control.get("mpirun_host_nproc_list", [])
        if len(hosts) != len(nprocs):
            issues.append(ValidationIssue("error", "control.mpirun_host_nproc_list", "MPI 主机列表和进程数列表长度应一致"))

    fixed_on = document.get("fixed_ibm_info", {}).get("use_fixed_immersed_boundary", False)
    dynamic_on = document.get("dynamic_ibm_info", {}).get("use_dynamic_immersed_boundary", False)
    global_on = (
        document.get("equation_info", {})
        .get("model_info", {})
        .get("ibm_model_info", {})
        .get("use_immersed_boundary", False)
    )
    if (fixed_on or dynamic_on) and not global_on:
        issues.append(ValidationIssue("error", "equation_info.model_info.ibm_model_info.use_immersed_boundary", "静态或动态 IBM 开启时，全局 IBM 开关也应开启"))

    species_count = infer_species_count(document)
    if species_count:
        expected = 6 + species_count
        initial_variables = soln_init.get("initial_variables", [])
        if len(initial_variables) != expected:
            issues.append(ValidationIssue("error", "soln_init_info.initial_variables", f"当前求解器要求 initial_variables 长度为 {expected}"))
        for index, zone in enumerate(document.get("gui_zonal_condition_list", [])):
            zone_vars = zone.get("initial_variables")
            if isinstance(zone_vars, list) and len(zone_vars) != expected:
                issues.append(ValidationIssue("error", f"gui_zonal_condition_list[{index}].initial_variables", f"当前求解器要求 initial_variables 长度为 {expected}"))
        _validate_boundary_mass_frac(document, species_count, issues)

    if soln_init.get("init_from_file"):
        if not soln_init.get("soln_file_name"):
            issues.append(ValidationIssue("error", "soln_init_info.soln_file_name", "init_from_file=true 时 soln_file_name 不能为空"))
    elif "init_from_file" in soln_init and not soln_init.get("initial_variables"):
        issues.append(ValidationIssue("error", "soln_init_info.initial_variables", "init_from_file=false 时 initial_variables 不能为空"))

    issues.extend(_validate_primitive_constrains(document))
    issues.extend(_validate_mmr_queue_refs(document))
    return issues


def _validate_boundary_mass_frac(document: dict[str, Any], species_count: int, issues: list[ValidationIssue]) -> None:
    boundary = document.get("boundary_info", {})
    for group_name, conditions in boundary.items():
        if not isinstance(conditions, list):
            continue
        names: set[str] = set()
        for index, condition in enumerate(conditions):
            if not isinstance(condition, dict):
                continue
            name = str(condition.get("bc_name", index))
            if name in names:
                issues.append(ValidationIssue("error", f"boundary_info.{group_name}", f"bc_name={name} 重复"))
            names.add(name)
            mass_frac = condition.get("mass_frac")
            if mass_frac is None:
                continue
            path = f"boundary_info.{group_name}[bc_name={name}].mass_frac"
            if len(mass_frac) != species_count:
                issues.append(ValidationIssue("error", path, f"当前求解器要求 mass_frac 长度为 {species_count}"))
            if abs(sum(mass_frac) - 1.0) > 1e-6:
                issues.append(ValidationIssue("warning", path, "mass_frac 求和建议为 1"))


def _validate_primitive_constrains(document: dict[str, Any]) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    equation_info = document.get("equation_info", {})
    if isinstance(equation_info, dict) and "primitive_constrains" in equation_info:
        constrains = equation_info.get("primitive_constrains")
        base_path = "equation_info.primitive_constrains"
    else:
        # 兼容旧版配置；新配置的 canonical 路径是 equation_info.*。
        constrains = document.get("material_info", {}).get("primitive_constrains")
        base_path = "material_info.primitive_constrains"
    if not isinstance(constrains, list):
        return issues
    for index, pair in enumerate(constrains):
        path = f"{base_path}[{index}]"
        if not (isinstance(pair, list) and len(pair) == 2 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in pair)):
            issues.append(ValidationIssue("error", path, "每一项应为 [min, max] 数值对"))
            continue
        if pair[0] > pair[1]:
            issues.append(ValidationIssue("error", path, "min 不能大于 max"))
    return issues


def _validate_mmr_queue_refs(document: dict[str, Any]) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    dynamic = document.get("dynamic_ibm_info", {})
    known_ids = {
        rule.get("mmr_id")
        for rule in dynamic.get("solid_mesh_move_rule", [])
        if isinstance(rule, dict)
    }
    # 动态 IBM 未开启时该配置不生效，只提示不报错
    level = "error" if dynamic.get("use_dynamic_immersed_boundary") else "warning"
    for group in dynamic.get("solid_group", []):
        if not isinstance(group, dict):
            continue
        group_name = group.get("group_name", "?")
        for mmr_id in group.get("mmr_queue", []):
            if mmr_id not in known_ids:
                issues.append(ValidationIssue(level, f"dynamic_ibm_info.solid_group[group_name={group_name}].mmr_queue", f"mmr_id={mmr_id} 在 solid_mesh_move_rule 中不存在"))
    return issues
