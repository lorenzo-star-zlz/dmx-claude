#!/usr/bin/python3
import pandas as pd
import shutil
import os
import argparse
import re

def detect_mpi_process_num(directory, data_type):
    """自动检测目录中指定数据类型的 MPI 进程数量"""
    if data_type == "probe":
        pattern = re.compile(r'\.part\.(\d+)\.probe\.csv$')
    elif data_type == "force":
        pattern = re.compile(r'\.part\.(\d+)\.wall_forces\.csv$')
    else:
        return None

    process_numbers = set()

    for filename in os.listdir(directory):
        match = pattern.search(filename)
        if match:
            process_numbers.add(int(match.group(1)))

    if process_numbers:
        max_process_num = max(process_numbers)
        return max_process_num + 1
    else:
        return None

def move_files_to_target_dir(soln_dir, target_dir, data_type):
    """移动指定类型的文件到目标目录，确保只移动part数据"""
    if data_type == "probe":
        part_pattern = r'\.part\.\d+\.probe\.csv$'
    elif data_type == "force":
        part_pattern = r'\.part\.\d+\.wall_forces\.csv$'
    else:
        return 0

    csv_files = [file for file in os.listdir(soln_dir)
                 if re.search(part_pattern, file)]
    moved_count = 0

    for csv_file in csv_files:
        src_path = os.path.join(soln_dir, csv_file)
        dst_path = os.path.join(target_dir, csv_file)

        if not os.path.exists(dst_path):
            shutil.move(src_path, dst_path)
            moved_count += 1
        else:
            os.remove(src_path)

    return moved_count

def check_data_completeness(target_dir, base_name, data_type, mpi_process_num):
    """检查指定基名的数据是否完整，返回缺少的部分和现有的部分"""
    missing_parts = []
    existing_parts = []

    for i in range(mpi_process_num):
        if data_type == "probe":
            part_file = os.path.join(target_dir, f"{base_name}.part.{i}.probe.csv")
        else:  # force
            part_file = os.path.join(target_dir, f"{base_name}.part.{i}.wall_forces.csv")

        if os.path.exists(part_file):
            existing_parts.append(i)
        else:
            missing_parts.append(i)

    return missing_parts, existing_parts

def move_incomplete_files_back(soln_dir, target_dir, base_name, data_type, mpi_process_num):
    """将不完整的数据文件移回原始目录"""
    moved_count = 0

    for i in range(mpi_process_num):
        if data_type == "probe":
            src_file = os.path.join(target_dir, f"{base_name}.part.{i}.probe.csv")
            dst_file = os.path.join(soln_dir, f"{base_name}.part.{i}.probe.csv")
        else:  # force
            src_file = os.path.join(target_dir, f"{base_name}.part.{i}.wall_forces.csv")
            dst_file = os.path.join(soln_dir, f"{base_name}.part.{i}.wall_forces.csv")

        if os.path.exists(src_file):
            shutil.move(src_file, dst_file)
            moved_count += 1

    return moved_count

def cleanup_directories(soln_dir, part_data_dir, merged_data_dir, data_type):
    """清理目录，确保数据类型的纯净性"""
    if data_type == "probe":
        part_pattern = r'\.part\.\d+\.probe\.csv$'
        merged_pattern = r'\.probe\.csv$'
    else:  # force
        part_pattern = r'\.part\.\d+\.wall_forces\.csv$'
        merged_pattern = r'\.wall_forces\.csv$'

    merged_subdir = os.path.join(merged_data_dir, f"{data_type}_data")
    if os.path.exists(merged_subdir):
        for filename in os.listdir(merged_subdir):
            file_path = os.path.join(merged_subdir, filename)
            if re.search(part_pattern, filename):
                dst_path = os.path.join(soln_dir, filename)
                shutil.move(file_path, dst_path)
                print(f"  注意: 将part数据 {filename} 从merged_data移回原始目录")

    part_subdir = os.path.join(part_data_dir, f"{data_type}_data")
    if os.path.exists(part_subdir):
        for filename in os.listdir(part_subdir):
            file_path = os.path.join(part_subdir, filename)
            if re.search(merged_pattern, filename) and not re.search(r'\.part\.', filename):
                merged_dst_path = os.path.join(merged_subdir, filename)
                os.makedirs(os.path.dirname(merged_dst_path), exist_ok=True)
                shutil.move(file_path, merged_dst_path)
                print(f"  注意: 将非part数据 {filename} 从part_data移到merged_data目录")

def merge_files(target_dir, soln_dir, data_type, mpi_process_num):
    """合并指定类型的文件，返回合并的数据框字典和成功/失败列表"""
    if data_type == "probe":
        file_pattern = r'\.part\.\d+\.probe\.csv$'
    elif data_type == "force":
        file_pattern = r'\.part\.\d+\.wall_forces\.csv$'
    else:
        return {}, [], []

    merged_dataframes = {}
    success_list = []
    failure_list = []

    # 找出所有不同的基名 (如 1-0.000001000000)
    base_names = set()
    for filename in os.listdir(target_dir):
        if re.search(file_pattern, filename):
            if data_type == "probe":
                base_name = re.sub(r'\.part\.\d+\.probe\.csv$', '', filename)
            else:  # force
                base_name = re.sub(r'\.part\.\d+\.wall_forces\.csv$', '', filename)
            base_names.add(base_name)

    print(f"  找到 {len(base_names)} 个时间步/数据集")

    for base_name in sorted(base_names):
        missing_parts, existing_parts = check_data_completeness(target_dir, base_name, data_type, mpi_process_num)

        if missing_parts:
            moved_back = move_incomplete_files_back(soln_dir, target_dir, base_name, data_type, mpi_process_num)
            failure_list.append({
                'base_name': base_name,
                'data_type': data_type,
                'missing_parts': missing_parts,
                'existing_parts': existing_parts,
                'total_expected': mpi_process_num,
                'files_moved_back': moved_back
            })
            continue

        part_file_all = []
        for i in range(mpi_process_num):
            if data_type == "probe":
                part_file = os.path.join(target_dir, f"{base_name}.part.{i}.probe.csv")
            else:  # force
                part_file = os.path.join(target_dir, f"{base_name}.part.{i}.wall_forces.csv")
            part_file_all.append(part_file)

        try:
            df_list = [pd.read_csv(f) for f in part_file_all]
            df_concat = pd.concat(df_list, ignore_index=True)

            # --- 终极修复版：联合分组与强制求和 ---
            if data_type == "force":
                # 1. 智能识别 ID 列和所有时间列
                id_col = df_concat.columns[0] # 默认第一列
                time_cols = []

                for col in df_concat.columns:
                    col_lower = str(col).strip().lower()
                    if col_lower in ['bc id', 'bc_id']:
                        id_col = col
                    elif 'time' in col_lower:
                        time_cols.append(col)

                # 2. 将除了 ID 和 Time 之外的所有列，强制转换为浮点数
                # errors='coerce' 保证遇到无法转换的字符时变为 NaN，而不是中断计算或保留字符串
                force_cols = [c for c in df_concat.columns if c != id_col and c not in time_cols]
                for col in force_cols:
                    df_concat[col] = pd.to_numeric(df_concat[col], errors='coerce')

                # 3. 联合分组：按 [BC ID, Time1, Time2...] 一起分组
                group_by_cols = [id_col] + time_cols

                # 4. 求和合并
                df_final = df_concat.groupby(group_by_cols, as_index=False).sum()

            else:
                # probe 探针数据直接保留拼接后的所有行
                df_final = df_concat
            # --------------------

            merged_dataframes[base_name] = df_final
            success_list.append({
                'base_name': base_name,
                'data_type': data_type,
                'total_parts': mpi_process_num
            })
        except Exception as e:
            failure_list.append({
                'base_name': base_name,
                'data_type': data_type,
                'error': str(e)
            })

    return merged_dataframes, success_list, failure_list

def save_merged_files(merged_dataframes, merged_data_dir, data_type):
    """保存合并后的文件到 merged_data 目录，确保不保存part数据"""
    os.makedirs(merged_data_dir, exist_ok=True)
    saved_count = 0

    for name, df in merged_dataframes.items():
        if data_type == "probe":
            output_filename = f'{name}.probe.csv'
        else:  # force
            output_filename = f'{name}.wall_forces.csv'

        if '.part.' in output_filename:
            output_filename = re.sub(r'\.part\.\d+', '', output_filename)

        output_path = os.path.join(merged_data_dir, output_filename)

        identifier_column = df.columns[0]
        sorted_df = df.sort_values(by=identifier_column)
        sorted_df.to_csv(output_path, index=False)
        saved_count += 1

    return saved_count

def process_data_type(soln_dir, part_data_dir, merged_data_dir, data_type, mpi_process_num):
    print(f"  处理 {data_type} 数据...")
    target_subdir = f"{data_type}_data"
    target_dir = os.path.join(part_data_dir, target_subdir)
    os.makedirs(target_dir, exist_ok=True)
    merged_subdir = os.path.join(merged_data_dir, target_subdir)
    os.makedirs(merged_subdir, exist_ok=True)
    cleanup_directories(soln_dir, part_data_dir, merged_data_dir, data_type)

    moved_count = move_files_to_target_dir(soln_dir, target_dir, data_type)
    if moved_count > 0:
        print(f"  已移动 {moved_count} 个 {data_type} 文件到 {target_subdir}/")

    actual_mpi_num = mpi_process_num
    if mpi_process_num is None:
        detected_num = detect_mpi_process_num(target_dir, data_type)
        if detected_num is not None:
            actual_mpi_num = detected_num
        else:
            actual_mpi_num = 4
    print(f"  使用 MPI 进程数量: {actual_mpi_num}")

    merged_dataframes, success_list, failure_list = merge_files(
        target_dir, soln_dir, data_type, actual_mpi_num
    )

    saved_count = 0
    if merged_dataframes:
        saved_count = save_merged_files(merged_dataframes, merged_subdir, data_type)
        print(f"  成功保存 {saved_count} 个 {data_type} 合并文件到 {target_subdir}/")

    total_attempted = len(success_list) + len(failure_list)
    return {
        'data_type': data_type, 'moved_files': moved_count, 'mpi_process_num': actual_mpi_num,
        'success_count': len(success_list), 'failure_count': len(failure_list),
        'total_attempted': total_attempted, 'saved_files': saved_count,
        'success_list': success_list, 'failure_list': failure_list
    }

def print_detailed_report(stats):
    print(f"\n{'='*60}")
    print("数据处理详细报告")
    print(f"{'='*60}")
    for stat in stats:
        data_type = stat['data_type']
        print(f"\n{data_type.upper()} 数据处理结果:")
        print(f"  - MPI 进程数量: {stat['mpi_process_num']}")
        print(f"  - 处理的数据集总数: {stat['total_attempted']}")
        print(f"  - 成功合并: {stat['success_count']} 失败: {stat['failure_count']}")

        if stat['failure_list']:
            print(f"\n  失败的数据集列表 (已移回原始目录):")
            for i, item in enumerate(stat['failure_list'][:5], 1):
                if 'error' in item:
                    print(f"    {i}. {item['base_name']} - 错误: {item['error']}")
                else:
                    print(f"    {i}. {item['base_name']} - 缺失部分")

def main():
    parser = argparse.ArgumentParser(description='合并 MPI 并行生成的 CSV 文件')
    parser.add_argument('-s', '--soln_dir', type=str, required=True, help='结果目录')
    parser.add_argument('-np', '--mpi_process_num', type=int, default=None, help='MPI 进程数量')
    parser.add_argument('-f', '--file_type', type=str, default='all', choices=['probe', 'force', 'all'])

    args = parser.parse_args()
    soln_dir = args.soln_dir
    part_data_dir = os.path.join(soln_dir, "data_part")
    merged_data_dir = os.path.join(soln_dir, "data_merged")

    if not os.path.exists(soln_dir):
        print(f"错误: 目录 '{soln_dir}' 不存在")
        return

    os.makedirs(part_data_dir, exist_ok=True)
    os.makedirs(merged_data_dir, exist_ok=True)

    data_types = ['probe', 'force'] if args.file_type == 'all' else [args.file_type]
    all_stats = [process_data_type(soln_dir, part_data_dir, merged_data_dir, dt, args.mpi_process_num) for dt in data_types]

    print_detailed_report(all_stats)

if __name__ == "__main__":
    main()
