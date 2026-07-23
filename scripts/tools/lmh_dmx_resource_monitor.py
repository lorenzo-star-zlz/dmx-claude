#!/usr/bin/env python3
"""
根据 dmxsol 日志综合显示仿真进度、旋转、CPU、内存、GPU 和归一化显存信息。

用法:
    ./lmh_simulation_resource_monitor_v1.py backPre120k_rerun.log
    ./lmh_simulation_resource_monitor_v1.py backPre120k_rerun.log --interval 1 --samples 3
"""

import argparse
import csv
import io
import json
import os
import re
import shlex
import subprocess
import sys
import time
import unicodedata
from pathlib import Path


CLK_TCK = os.sysconf("SC_CLK_TCK")
LOGICAL_CPUS = os.cpu_count() or 1
STATE_NAMES = {
    "R": "运行",
    "S": "休眠",
    "D": "不可中断休眠",
    "T": "停止",
    "t": "跟踪停止",
    "Z": "僵尸",
    "I": "空闲",
    "X": "死亡",
}


def read_key_values(path):
    values = {}
    with open(path, "r", encoding="utf-8", errors="replace") as stream:
        for line in stream:
            if ":" in line:
                key, value = line.split(":", 1)
                values[key] = value.strip()
    return values


def read_task_stat(pid, tid):
    """读取 /proc/.../stat，返回线程名、CPU tick 和当前逻辑核。"""
    text = Path(f"/proc/{pid}/task/{tid}/stat").read_text(
        encoding="utf-8", errors="replace"
    )
    left = text.find("(")
    right = text.rfind(")")
    if left < 0 or right < left:
        raise ValueError("invalid /proc stat format")
    name = text[left + 1:right]
    fields = text[right + 2:].split()  # fields[0] 对应 stat 的第3列 state
    ticks = int(fields[11]) + int(fields[12])  # utime(14) + stime(15)
    processor = int(fields[36])               # processor(39)
    state = fields[0]
    return {"name": name, "ticks": ticks, "cpu": processor, "state": state}


def read_threads(pid):
    task_dir = Path(f"/proc/{pid}/task")
    result = {}
    for entry in task_dir.iterdir():
        if not entry.name.isdigit():
            continue
        tid = int(entry.name)
        try:
            stat = read_task_stat(pid, tid)
            status = read_key_values(entry / "status")
            stat["allowed"] = status.get("Cpus_allowed_list", "?")
            result[tid] = stat
        except (FileNotFoundError, ProcessLookupError, PermissionError, ValueError):
            # 线程可能在读取期间退出
            continue
    return result


def read_cpu_times():
    result = {}
    with open("/proc/stat", "r", encoding="ascii") as stream:
        for line in stream:
            fields = line.split()
            label = fields[0]
            if not label.startswith("cpu") or label == "cpu" or not label[3:].isdigit():
                continue
            values = [int(value) for value in fields[1:]]
            total = sum(values)
            idle = values[3] + (values[4] if len(values) > 4 else 0)
            result[int(label[3:])] = (total, idle)
    return result


def calculate_core_usage(before, after):
    usage = {}
    for cpu, (total_after, idle_after) in after.items():
        if cpu not in before:
            continue
        total_before, idle_before = before[cpu]
        total_delta = total_after - total_before
        idle_delta = idle_after - idle_before
        if total_delta > 0:
            usage[cpu] = max(0.0, min(100.0, 100.0 * (total_delta - idle_delta) / total_delta))
    return usage


def human_kib(value):
    try:
        kib = int(value.split()[0])
    except (AttributeError, ValueError, IndexError):
        return "N/A"
    if kib >= 1024 * 1024:
        return f"{kib / 1024 / 1024:.2f} GiB"
    if kib >= 1024:
        return f"{kib / 1024:.2f} MiB"
    return f"{kib} KiB"


def affinity_description(allowed):
    if allowed == "?":
        return "未知"
    if allowed.isdigit():
        return f"固定绑定: CPU {allowed}"
    if allowed == f"0-{LOGICAL_CPUS - 1}":
        return f"未绑定 (0-{LOGICAL_CPUS - 1} 可迁移)"
    return f"限制在: {allowed}"


def usage_range(values):
    if not values:
        return "N/A"
    low, high = min(values), max(values)
    if abs(high - low) < 0.05:
        return f"{high:.1f}%"
    return f"{low:.1f}%–{high:.1f}%"


def display_width(text):
    """计算终端显示宽度，中文字符按2列计算。"""
    return sum(2 if unicodedata.east_asian_width(char) in ("W", "F") else 1 for char in str(text))


def pad_cell(text, width, align="left"):
    text = str(text)
    padding = max(0, width - display_width(text))
    if align == "right":
        return " " * padding + text
    return text + " " * padding


def print_readable_table(headers, rows, right_aligned=None):
    """输出适合终端阅读的对齐表格。"""
    right_aligned = set(right_aligned or [])
    widths = []
    for column, header in enumerate(headers):
        widths.append(max([display_width(header)] + [display_width(row[column]) for row in rows]))

    def border(left, middle, right, fill="─"):
        return left + middle.join(fill * (width + 2) for width in widths) + right

    print(border("┌", "┬", "┐"))
    print("│ " + " │ ".join(pad_cell(header, widths[i]) for i, header in enumerate(headers)) + " │")
    print(border("├", "┼", "┤"))
    for row in rows:
        cells = []
        for i, value in enumerate(row):
            cells.append(pad_cell(value, widths[i], "right" if i in right_aligned else "left"))
        print("│ " + " │ ".join(cells) + " │")
    print(border("└", "┴", "┘"))


def extract_running_command(log_path):
    """从日志的 Running command: 提取完整命令行。"""
    with open(log_path, "r", encoding="utf-8", errors="replace") as stream:
        lines = stream.readlines()

    for index, line in enumerate(lines):
        marker_pos = line.find("Running command:")
        if marker_pos < 0:
            continue

        same_line = line[marker_pos + len("Running command:"):].strip()
        if same_line:
            return same_line

        for following in lines[index + 1:]:
            candidate = following.strip()
            if candidate:
                return candidate
        break

    raise ValueError("日志中未找到 Running command: 或其后的命令行")


def solver_argv_from_running_command(command_text):
    """从 mpirun 命令中提取最终 dmxsol.* 的 argv。"""
    try:
        argv = shlex.split(command_text)
    except ValueError as exc:
        raise ValueError(f"Running command 无法解析: {exc}") from exc

    for index, argument in enumerate(argv):
        if Path(argument).name.startswith("dmxsol."):
            return argv[index:]
    raise ValueError("Running command 中未找到 dmxsol.* 求解器可执行文件")


def read_process_argv(pid):
    raw = Path(f"/proc/{pid}/cmdline").read_bytes()
    return [part.decode("utf-8", errors="replace") for part in raw.split(b"\0") if part]


def format_argv(argv):
    """生成可读命令行，兼容较旧 Python 3。"""
    return " ".join(shlex.quote(argument) for argument in argv)


def find_pid_from_log(log_path):
    """
    使用日志 Running command 中的求解器 argv 精确匹配 /proc。
    对相对输入文件，还会校验进程 cwd 与日志目录相同。
    """
    log_path = Path(log_path).expanduser().resolve()
    command_text = extract_running_command(log_path)
    expected_argv = solver_argv_from_running_command(command_text)
    expected_cwd = log_path.parent
    input_is_relative = len(expected_argv) > 1 and not os.path.isabs(expected_argv[1])
    matches = []

    for proc_dir in Path("/proc").iterdir():
        if not proc_dir.name.isdigit():
            continue
        pid = int(proc_dir.name)
        try:
            actual_argv = read_process_argv(pid)
            # 精确匹配最终求解器 argv，因此不会把 mpirun 本身误认为求解器。
            if actual_argv != expected_argv:
                continue
            if input_is_relative and Path(os.readlink(proc_dir / "cwd")).resolve() != expected_cwd:
                continue
            matches.append(pid)
        except (FileNotFoundError, ProcessLookupError, PermissionError, OSError):
            continue

    if not matches:
        raise ValueError(
            "未找到与 Running command 精确匹配的运行中求解器进程\n"
            f"期望 argv: {format_argv(expected_argv)}"
        )
    if len(matches) > 1:
        raise ValueError(
            f"找到多个精确匹配的求解器 PID: {matches}。"
            "这可能是多 MPI rank 任务，请直接指定 PID。"
        )
    return matches[0], command_text, expected_argv


def get_nested(data, key_path, default=None):
    current = data
    for key in key_path.split("."):
        if not isinstance(current, dict) or key not in current:
            return default
        current = current[key]
    return current


def extract_config_from_log(log_text):
    """从 dmxsol 日志中提取并解析 config JSON，不生成中间文件。"""
    pattern = re.compile(
        r'"config"\s*:\s*\{[\s\S]*?(?=\s*Parsed JSON input is repeated as above)',
        re.DOTALL,
    )
    match = pattern.search(log_text)
    if not match:
        raise ValueError("日志中未找到完整的 config JSON")

    config_text = match.group()
    config_text = re.sub(r"\s*This is the MPI rank[\s\S]*?\]", "", config_text)
    config_text = re.sub(r'"\s*\n\s*:', '":', config_text)
    config_text = re.sub(r"([a-zA-Z0-9_])\n([a-zA-Z0-9_])", r"\1\2", config_text)
    try:
        return json.loads("{" + config_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"config JSON 解析失败: {exc}") from exc


def parse_monitor_samples(log_text):
    physical_times = []
    wall_times = []
    for line in log_text.splitlines():
        if "simulation time reached with monitor" not in line or "[Wall time:" not in line:
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        try:
            physical_time = float(parts[1].rstrip(":"))
            wall_time = float(line.split("[Wall time:", 1)[1].split("]", 1)[0].strip())
        except (ValueError, IndexError):
            continue
        physical_times.append(physical_time)
        wall_times.append(wall_time)
    return physical_times, wall_times


def positive_intervals(values):
    return [current - previous for previous, current in zip(values, values[1:]) if current > previous]


def extract_mesh_cells(log_text):
    matches = re.findall(r"Mesh total cell counts:\s*([\d,]+)", log_text, re.IGNORECASE)
    return int(matches[-1].replace(",", "")) if matches else None


def calculate_total_solution_points(mesh_cells, solver_signature):
    if mesh_cells is None:
        return None
    signatures = solver_signature if isinstance(solver_signature, (list, tuple)) else [solver_signature]
    for signature in signatures:
        order_match = re.search(r"(?:^|\.)k(\d+)(?:\.|$)", str(signature))
        if order_match:
            points_per_direction = int(order_match.group(1)) + 1
            return mesh_cells * points_per_direction ** 3
    return None


def extract_rotational_rpms(config):
    rules = get_nested(config, "mesh_move_rules.uniform_speed_rigid_body_move", []) or []
    rpms = []
    for rule in rules:
        if isinstance(rule, dict) and rule.get("is_rotational") is True:
            rpm = rule.get("angular_speed_in_rpm")
            if rpm is not None:
                rpms.append(float(rpm))
    return sorted(set(rpms))


def extract_deploy_id(log_text):
    matches = re.findall(r"deploy ID:\s*(\d+)", log_text, re.IGNORECASE)
    return matches[-1] if matches else None


def parse_number(text):
    match = re.search(
        r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?",
        str(text),
    )
    return float(match.group()) if match else None


def run_nvidia_smi(arguments):
    return subprocess.check_output(
        ["nvidia-smi"] + arguments,
        text=True,
        stderr=subprocess.STDOUT,
    )


def query_process_gpus(pid):
    """返回该 PID 逐 GPU 显存，以及整卡实时利用率等信息。"""
    gpu_output = run_nvidia_smi([
        "--query-gpu=index,uuid,name,memory.total,memory.used,utilization.gpu,temperature.gpu,power.draw",
        "--format=csv,noheader,nounits",
    ])
    gpus_by_uuid = {}
    for row in csv.reader(io.StringIO(gpu_output)):
        if len(row) < 8:
            continue
        values = [value.strip() for value in row]
        gpus_by_uuid[values[1]] = {
            "index": values[0],
            "uuid": values[1],
            "name": values[2],
            "total_mib": parse_number(values[3]),
            "device_used_mib": parse_number(values[4]),
            "utilization": parse_number(values[5]),
            "temperature": parse_number(values[6]),
            "power_w": parse_number(values[7]),
        }

    app_output = run_nvidia_smi([
        "--query-compute-apps=gpu_uuid,pid,used_memory",
        "--format=csv,noheader,nounits",
    ])
    process_gpus = []
    for row in csv.reader(io.StringIO(app_output)):
        if len(row) < 3:
            continue
        gpu_uuid, process_pid, used_memory = [value.strip() for value in row[:3]]
        if process_pid != str(pid):
            continue
        gpu = dict(gpus_by_uuid.get(gpu_uuid, {"uuid": gpu_uuid, "index": "?", "name": "?"}))
        gpu["process_used_mib"] = parse_number(used_memory)
        process_gpus.append(gpu)

    process_gpus.sort(key=lambda gpu: int(gpu["index"]) if str(gpu["index"]).isdigit() else 999999)
    return process_gpus


def format_float(value, digits=2, suffix=""):
    return "N/A" if value is None else f"{value:.{digits}f}{suffix}"


def main():
    parser = argparse.ArgumentParser(
        description="根据 dmxsol 日志自动定位 PID，并综合显示仿真、CPU、内存和 GPU 信息"
    )
    parser.add_argument("log_file", help="包含 Running command: 和 config 的 dmxsol 日志文件")
    parser.add_argument("--interval", type=float, default=1.0, help="每次采样间隔秒数，默认 1")
    parser.add_argument("--samples", type=int, default=3, help="采样区间数，默认 3")
    args = parser.parse_args()

    if args.interval <= 0 or args.samples < 1:
        parser.error("--interval 必须大于0，--samples 必须大于等于1")

    log_path = Path(args.log_file).expanduser().resolve()
    try:
        log_text = log_path.read_text(encoding="utf-8", errors="replace")
    except (FileNotFoundError, PermissionError, OSError) as exc:
        print(f"错误: 无法读取日志 {log_path}: {exc}", file=sys.stderr)
        return 1

    try:
        config = extract_config_from_log(log_text)
    except ValueError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1

    pid = None
    pid_error = None
    running_command = None
    solver_argv = None
    try:
        pid, running_command, solver_argv = find_pid_from_log(log_path)
    except (FileNotFoundError, PermissionError, ValueError) as exc:
        pid_error = str(exc)
        try:
            running_command = extract_running_command(log_path)
            solver_argv = solver_argv_from_running_command(running_command)
        except (FileNotFoundError, PermissionError, ValueError):
            pass

    solver_signature = get_nested(config, "control.solver_signature")
    mesh_cells = extract_mesh_cells(log_text)
    total_solution_points = calculate_total_solution_points(mesh_cells, solver_signature)
    monitor_time = parse_number(get_nested(config, "control.monitor_time_interval"))
    physical_times, wall_times = parse_monitor_samples(log_text)
    monitor_intervals = positive_intervals(wall_times)
    average_wall_interval = (
        sum(monitor_intervals) / len(monitor_intervals) if monitor_intervals else None
    )
    rpms = extract_rotational_rpms(config)

    print("=" * 72)
    print("仿真与旋转信息")
    print("=" * 72)
    print(f"日志: {log_path}")
    print(f"dmxsol deploy ID: {extract_deploy_id(log_text) or 'N/A'}")
    print(f"solver signature: {solver_signature or 'N/A'}")
    print(f"网格单元数: {mesh_cells:,}" if mesh_cells is not None else "网格单元数: N/A")
    if total_solution_points is not None:
        print(
            f"总求解点数: {total_solution_points:,} "
            f"({total_solution_points / 1e7:.3f} 个千万点)"
        )
    else:
        print("总求解点数: N/A（无法从网格数或 k 阶数解析）")

    configured_gpus = get_nested(config, "control.hardware_device_id_list", []) or []
    flattened_gpus = []
    for item in configured_gpus:
        flattened_gpus.extend(item if isinstance(item, list) else [item])
    print(f"配置 GPU: {flattened_gpus or 'N/A'}")
    print(f"monitor 物理时间间隔: {format_float(monitor_time, 10, ' 秒')}")
    print(f"monitor 墙时间样本数: {len(wall_times)}")
    print(f"平均 monitor 墙时间间隔: {format_float(average_wall_interval, 2, ' 秒')}")

    print("\n旋转与时间:")
    if not rpms:
        print("  RPM: N/A（config 中未找到旋转区域）")
    else:
        print(f"  RPM: {', '.join(f'{rpm:g}' for rpm in rpms)}")
        if len(rpms) > 1:
            print("  提示: 检测到多个不同 RPM，以下按各转速分别计算。")
        for rpm in rpms:
            if rpm == 0:
                print("  RPM 0: 无法计算转 1° 时间")
                continue
            physical_per_degree = 60.0 / (abs(rpm) * 360.0)
            print(f"  RPM {rpm:g} 转 1° 物理时间: {physical_per_degree:.10f} 秒")
            if monitor_time and average_wall_interval is not None:
                wall_per_degree = physical_per_degree / monitor_time * average_wall_interval
                print(
                    f"  RPM {rpm:g} 转 1° 墙时间: {wall_per_degree:.2f} 秒 "
                    f"({wall_per_degree / 60:.2f} 分钟, {wall_per_degree / 3600:.4f} 小时)"
                )
            else:
                print(f"  RPM {rpm:g} 转 1° 墙时间: N/A（monitor 样本不足）")

    if physical_times:
        latest_physical = physical_times[-1]
        print(f"  当前物理时间: {latest_physical:.10g} 秒")
        if len(rpms) == 1:
            rotated_degrees = rpms[0] / 60.0 * 360.0 * latest_physical
            print(f"  当前累计转角: {rotated_degrees:.2f}° ({rotated_degrees / 360:.2f} 圈)")
    if wall_times:
        print(f"  日志累计墙时间: {wall_times[-1]:.2f} 秒 ({wall_times[-1] / 3600:.2f} 小时)")

    start_time = parse_number(get_nested(config, "control.start_time"))
    end_time = parse_number(get_nested(config, "control.end_time"))
    if (
        start_time is not None and end_time is not None and monitor_time
        and average_wall_interval is not None and wall_times
    ):
        estimated_total_wall = (end_time - start_time) / monitor_time * average_wall_interval
        estimated_left = max(0.0, estimated_total_wall - wall_times[-1])
        print(f"  预估剩余墙时间: {estimated_left / 3600:.2f} 小时 ({estimated_left / 86400:.2f} 天)")

    print("\n" + "=" * 72)
    print("运行中进程定位")
    print("=" * 72)
    if running_command:
        print(f"Running command: {running_command}")
    if solver_argv:
        print(f"精确匹配求解器 argv: {format_argv(solver_argv)}")
    if pid is None:
        print(f"错误: 无法从日志定位运行中 PID: {pid_error}", file=sys.stderr)
        print(
            "提示: 请确认作业仍在运行、日志属于当前主机，并且 Running command: "
            "中的求解器与 JSON 参数与当前进程一致。无法输出实时 CPU、内存和 GPU 信息。",
            file=sys.stderr,
        )
        return 1
    print(f"自动定位 PID: {pid}")

    proc_dir = Path(f"/proc/{pid}")
    if not proc_dir.is_dir():
        print(f"错误: PID {pid} 不存在或已经退出", file=sys.stderr)
        return 1

    try:
        process_status = read_key_values(proc_dir / "status")
        initial_threads = read_threads(pid)
        previous_cpu_times = read_cpu_times()
    except PermissionError:
        print(f"错误: 没有权限读取 PID {pid} 的 /proc 信息", file=sys.stderr)
        return 1

    if not initial_threads:
        print(f"错误: 未读取到 PID {pid} 的线程", file=sys.stderr)
        return 1

    core_samples = {cpu: [] for cpu in previous_cpu_times}
    sample_started = time.monotonic()

    for _ in range(args.samples):
        time.sleep(args.interval)
        current_cpu_times = read_cpu_times()
        for cpu, value in calculate_core_usage(previous_cpu_times, current_cpu_times).items():
            core_samples.setdefault(cpu, []).append(value)
        previous_cpu_times = current_cpu_times

    elapsed = time.monotonic() - sample_started
    final_threads = read_threads(pid)

    rows = []
    for tid, final in final_threads.items():
        initial = initial_threads.get(tid)
        if initial is None:
            thread_cpu = None
        else:
            tick_delta = max(0, final["ticks"] - initial["ticks"])
            # 单线程理论上限为100%；避免tick离散带来的轻微超限。
            thread_cpu = min(100.0, 100.0 * tick_delta / CLK_TCK / elapsed)
        rows.append((tid, final, thread_cpu))

    rows.sort(key=lambda row: (-(row[2] if row[2] is not None else -1), row[0]))
    total_thread_cpu = sum(value for _, _, value in rows if value is not None)

    print("\n" + "=" * 72)
    print("CPU 线程信息")
    print("=" * 72)
    print(f"PID: {pid}  进程: {process_status.get('Name', '?')}")
    print(f"逻辑 CPU 数: {LOGICAL_CPUS}  采样: {args.samples} × {args.interval:g} 秒")
    print(f"进程实时 CPU 合计: {total_thread_cpu:.1f}% (约 {total_thread_cpu / 100:.2f} 个逻辑核)")
    print()
    visible_rows = [row for row in rows if row[1]["state"] != "S"]
    sleeping_thread_count = len(rows) - len(visible_rows)
    print(f"已过滤休眠线程: {sleeping_thread_count} 个；当前显示: {len(visible_rows)} 个非休眠线程")
    print()
    table_rows = []
    for tid, info, thread_cpu in visible_rows:
        tid_label = f"{tid} (主线程)" if tid == pid else str(tid)
        thread_cpu_text = "N/A" if thread_cpu is None else f"{thread_cpu:.1f}%"
        core_usage_text = usage_range(core_samples.get(info["cpu"], []))
        state_text = f"{info['state']} ({STATE_NAMES.get(info['state'], '未知')})"
        table_rows.append(
            (
                tid_label,
                affinity_description(info["allowed"]),
                f"CPU {info['cpu']}",
                thread_cpu_text,
                core_usage_text,
                state_text,
                info["name"],
            )
        )
    print_readable_table(
        ("线程 TID", "CPU 绑定", "当前核心", "线程 CPU", "核心实时利用率", "状态", "名称"),
        table_rows,
        right_aligned=(2, 3, 4),
    )

    print("\n" + "=" * 72)
    print("内存占用")
    print("=" * 72)
    memory_fields = (
        ("VmRSS", "当前物理内存 RSS"),
        ("VmHWM", "峰值物理内存"),
        ("RssAnon", "匿名物理内存"),
        ("RssFile", "文件映射物理内存"),
        ("VmSize", "虚拟内存"),
        ("VmSwap", "Swap"),
    )
    for key, label in memory_fields:
        print(f"  {label}: {human_kib(process_status.get(key))}")

    try:
        meminfo = read_key_values("/proc/meminfo")
        mem_total = meminfo.get("MemTotal")
        mem_available = meminfo.get("MemAvailable")
        rss_kib = int(process_status.get("VmRSS", "0 kB").split()[0])
        total_kib = int(mem_total.split()[0]) if mem_total else 0
        print(f"  主机物理内存总量: {human_kib(mem_total)}")
        print(f"  主机当前可用内存: {human_kib(mem_available)}")
        if total_kib:
            print(f"  占主机物理内存: {100.0 * rss_kib / total_kib:.2f}%")
        if total_solution_points:
            rss_per_10m_mib = (rss_kib / 1024.0) * 1e7 / total_solution_points
            hwm_kib = int(process_status.get("VmHWM", "0 kB").split()[0])
            hwm_per_10m_mib = (hwm_kib / 1024.0) * 1e7 / total_solution_points
            print(
                f"  每 1000 万求解点当前物理内存 RSS: "
                f"{rss_per_10m_mib:.2f} MiB ({rss_per_10m_mib / 1024:.3f} GiB)"
            )
            print(
                f"  每 1000 万求解点峰值物理内存: "
                f"{hwm_per_10m_mib:.2f} MiB ({hwm_per_10m_mib / 1024:.3f} GiB)"
            )
    except (ValueError, IndexError):
        pass

    print("\n" + "=" * 72)
    print("GPU 显存与每 1000 万求解点显存")
    print("=" * 72)
    try:
        process_gpus = query_process_gpus(pid)
    except (FileNotFoundError, subprocess.CalledProcessError, OSError) as exc:
        print(f"GPU 信息获取失败: {exc}")
        process_gpus = []

    if not process_gpus:
        print(f"未在 nvidia-smi compute-apps 中找到 PID {pid} 的 GPU 显存记录。")
    else:
        gpu_rows = []
        total_process_gpu_mib = 0.0
        for gpu in process_gpus:
            process_mib = gpu.get("process_used_mib")
            if process_mib is not None:
                total_process_gpu_mib += process_mib
            normalized_mib = (
                process_mib * 1e7 / total_solution_points
                if process_mib is not None and total_solution_points
                else None
            )
            gpu_rows.append((
                f"GPU {gpu.get('index', '?')}",
                gpu.get("name", "?"),
                format_float(process_mib, 0, " MiB"),
                format_float(gpu.get("total_mib"), 0, " MiB"),
                format_float(gpu.get("device_used_mib"), 0, " MiB"),
                format_float(gpu.get("utilization"), 0, "%"),
                format_float(gpu.get("temperature"), 0, "°C"),
                format_float(gpu.get("power_w"), 0, " W"),
                format_float(normalized_mib, 2, " MiB"),
            ))
        print_readable_table(
            ("GPU", "型号", "PID 显存", "GPU 总显存", "整卡已用", "GPU 利用率", "温度", "功耗", "每千万点 PID 显存"),
            gpu_rows,
            right_aligned=(2, 3, 4, 5, 6, 7, 8),
        )
        print(f"PID {pid} GPU 显存合计: {total_process_gpu_mib:.0f} MiB ({total_process_gpu_mib / 1024:.2f} GiB)")
        if total_solution_points:
            normalized_total_mib = total_process_gpu_mib * 1e7 / total_solution_points
            print(
                f"每 1000 万求解点显存（所有 GPU 合计）: "
                f"{normalized_total_mib:.2f} MiB ({normalized_total_mib / 1024:.3f} GiB)"
            )
        else:
            print("每 1000 万求解点显存: N/A（总求解点数不可用）")

    return 0


if __name__ == "__main__":
    sys.exit(main())
