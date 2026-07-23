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

    # 收集所有文件的进程编号
    for filename in os.listdir(directory):
        match = pattern.search(filename)
        if match:
            process_numbers.add(int(match.group(1)))

    if process_numbers:
        # 找到最大进程编号，加1得到进程数量（因为编号从0开始）
        max_process_num = max(process_numbers)
        return max_process_num + 1
    else:
        return None

def move_files_to_target_dir(soln_dir, target_dir, data_type):
    """移动指定类型的文件到目标目录，确保只移动part数据"""
    if data_type == "probe":
        part_pattern = r'\.part\.\d+\.probe\.csv$'
        suffix = ".probe.csv"
    elif data_type == "force":
        part_pattern = r'\.part\.\d+\.wall_forces\.csv$'
        suffix = ".wall_forces.csv"
    else:
        return 0

    # 只移动part数据文件
    csv_files = [file for file in os.listdir(soln_dir)
                 if re.search(part_pattern, file)]
    moved_count = 0

    for csv_file in csv_files:
        src_path = os.path.join(soln_dir, csv_file)
        dst_path = os.path.join(target_dir, csv_file)

        # 检查目标文件是否已存在
        if not os.path.exists(dst_path):
            shutil.move(src_path, dst_path)
            moved_count += 1
        # 如果目标文件已存在，但源文件也存在，直接删除源文件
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
        suffix = ".probe.csv"
    else:  # force
        part_pattern = r'\.part\.\d+\.wall_forces\.csv$'
        merged_pattern = r'\.wall_forces\.csv$'
        suffix = ".wall_forces.csv"

    # 清理 merged_data 目录中的 part 数据
    merged_subdir = os.path.join(merged_data_dir, f"{data_type}_data")
    if os.path.exists(merged_subdir):
        for filename in os.listdir(merged_subdir):
            file_path = os.path.join(merged_subdir, filename)
            if re.search(part_pattern, filename):
                # 这是part数据，不应该在merged_data目录中，移回soln_dir
                dst_path = os.path.join(soln_dir, filename)
                shutil.move(file_path, dst_path)
                print(f"  注意: 将part数据 {filename} 从merged_data移回原始目录")

    # 清理 part_data 目录中的非part数据
    part_subdir = os.path.join(part_data_dir, f"{data_type}_data")
    if os.path.exists(part_subdir):
        for filename in os.listdir(part_subdir):
            file_path = os.path.join(part_subdir, filename)
            # 检查是否是非part数据（包含后缀但不包含.part.）
            if re.search(merged_pattern, filename) and not re.search(r'\.part\.', filename):
                # 这是合并后的数据，不应该在part_data目录中，移动到merged_data目录
                merged_dst_path = os.path.join(merged_subdir, filename)
                os.makedirs(os.path.dirname(merged_dst_path), exist_ok=True)
                shutil.move(file_path, merged_dst_path)
                print(f"  注意: 将非part数据 {filename} 从part_data移到merged_data目录")

def merge_files(target_dir, soln_dir, data_type, mpi_process_num):
    """合并指定类型的文件，返回合并的数据框字典和成功/失败列表"""
    if data_type == "probe":
        suffix = ".probe.csv"
        file_pattern = r'\.part\.\d+\.probe\.csv$'
    elif data_type == "force":
        suffix = ".wall_forces.csv"
        file_pattern = r'\.part\.\d+\.wall_forces\.csv$'
    else:
        return {}, [], []

    merged_dataframes = {}
    success_list = []
    failure_list = []

    # 找出所有不同的基名
    base_names = set()
    for filename in os.listdir(target_dir):
        if re.search(file_pattern, filename):
            # 提取基名（去除 .part.X.probe.csv 或 .part.X.wall_forces.csv）
            if data_type == "probe":
                base_name = re.sub(r'\.part\.\d+\.probe\.csv$', '', filename)
            else:  # force
                base_name = re.sub(r'\.part\.\d+\.wall_forces\.csv$', '', filename)
            base_names.add(base_name)

    print(f"  找到 {len(base_names)} 个数据集")

    # 针对每个基名进行合并
    for base_name in sorted(base_names):
        # 检查数据完整性
        missing_parts, existing_parts = check_data_completeness(target_dir, base_name, data_type, mpi_process_num)

        if missing_parts:
            # 数据不完整，移回原始目录并添加到失败列表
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

        # 数据完整，开始合并
        part_file_all = []
        for i in range(mpi_process_num):
            if data_type == "probe":
                part_file = os.path.join(target_dir, f"{base_name}.part.{i}.probe.csv")
            else:  # force
                part_file = os.path.join(target_dir, f"{base_name}.part.{i}.wall_forces.csv")
            part_file_all.append(part_file)

        try:
            df_part_0 = pd.read_csv(part_file_all[0])
            for i in range(1, mpi_process_num):
                df_part = pd.read_csv(part_file_all[i])
                df_part_0 = pd.concat([df_part_0, df_part], ignore_index=True)

            merged_dataframes[base_name] = df_part_0
            success_list.append({
                'base_name': base_name,
                'data_type': data_type,
                'total_parts': mpi_process_num
            })
        except Exception as e:
            # 合并过程中发生错误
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

        # 确保文件名不包含".part."，保证merged_data目录的纯净性
        if '.part.' in output_filename:
            # 如果意外包含了part，修正文件名
            output_filename = re.sub(r'\.part\.\d+', '', output_filename)

        output_path = os.path.join(merged_data_dir, output_filename)

        # 假设第一列是标识符列，按此排序
        identifier_column = df.columns[0]
        sorted_df = df.sort_values(by=identifier_column)
        sorted_df.to_csv(output_path, index=False)
        saved_count += 1

    return saved_count

def process_data_type(soln_dir, part_data_dir, merged_data_dir, data_type, mpi_process_num):
    """处理特定类型的数据，返回成功和失败统计"""
    print(f"  处理 {data_type} 数据...")

    # 创建目标子目录
    target_subdir = f"{data_type}_data"
    target_dir = os.path.join(part_data_dir, target_subdir)
    os.makedirs(target_dir, exist_ok=True)

    # 创建合并数据目录
    merged_subdir = os.path.join(merged_data_dir, target_subdir)
    os.makedirs(merged_subdir, exist_ok=True)

    # 清理目录，确保数据类型的纯净性
    cleanup_directories(soln_dir, part_data_dir, merged_data_dir, data_type)

    # 移动文件到目标目录
    moved_count = move_files_to_target_dir(soln_dir, target_dir, data_type)
    if moved_count > 0:
        print(f"  已移动 {moved_count} 个 {data_type} 文件到 {target_subdir}/")

    # 自动检测 MPI 进程数量（如果未指定）
    actual_mpi_num = mpi_process_num
    if mpi_process_num is None:
        detected_num = detect_mpi_process_num(target_dir, data_type)
        if detected_num is not None:
            actual_mpi_num = detected_num
        else:
            # 如果未能检测到，使用默认值
            actual_mpi_num = 4

    print(f"  使用 MPI 进程数量: {actual_mpi_num}")

    # 合并文件
    merged_dataframes, success_list, failure_list = merge_files(
        target_dir, soln_dir, data_type, actual_mpi_num
    )

    # 保存合并后的文件
    saved_count = 0
    if merged_dataframes:
        saved_count = save_merged_files(merged_dataframes, merged_subdir, data_type)
        print(f"  成功保存 {saved_count} 个 {data_type} 合并文件到 {target_subdir}/")

    # 统计信息
    total_attempted = len(success_list) + len(failure_list)

    return {
        'data_type': data_type,
        'moved_files': moved_count,
        'mpi_process_num': actual_mpi_num,
        'success_count': len(success_list),
        'failure_count': len(failure_list),
        'total_attempted': total_attempted,
        'saved_files': saved_count,
        'success_list': success_list,
        'failure_list': failure_list
    }

def print_detailed_report(stats):
    """打印详细的处理报告"""
    print(f"\n{'='*60}")
    print("数据处理详细报告")
    print(f"{'='*60}")

    for stat in stats:
        data_type = stat['data_type']
        print(f"\n{data_type.upper()} 数据处理结果:")
        print(f"  - MPI 进程数量: {stat['mpi_process_num']}")
        print(f"  - 处理的数据集总数: {stat['total_attempted']}")
        print(f"  - 成功合并的数据集: {stat['success_count']}")
        print(f"  - 失败的数据集: {stat['failure_count']}")
        print(f"  - 保存的合并文件: {stat['saved_files']}")

        # 打印成功列表
        if stat['success_list']:
            print(f"\n  成功合并的数据集列表:")
            for i, item in enumerate(stat['success_list'][:10], 1):
                print(f"    {i}. {item['base_name']} ({item['total_parts']} 个部分)")
            if len(stat['success_list']) > 10:
                print(f"    ... 以及 {len(stat['success_list']) - 10} 个其他数据集")

        # 打印失败列表及原因
        if stat['failure_list']:
            print(f"\n  失败的数据集列表 (已移回原始目录):")
            for i, item in enumerate(stat['failure_list'][:5], 1):
                if 'missing_parts' in item:
                    print(f"    {i}. {item['base_name']} - 缺少部分: {item['missing_parts']} (共有部分: {item['existing_parts']})")
                elif 'error' in item:
                    print(f"    {i}. {item['base_name']} - 错误: {item['error']}")
            if len(stat['failure_list']) > 5:
                print(f"    ... 以及 {len(stat['failure_list']) - 5} 个其他失败数据集")

def main():
    # 创建 ArgumentParser 对象
    parser = argparse.ArgumentParser(description='合并 MPI 并行生成的 CSV 文件')

    # 添加参数
    parser.add_argument('-s', '--soln_dir', type=str, required=True,
                        help='结果目录')
    # parser.add_argument('-r', '--result_dir', type=str, default='part_data',
    #                     help='存储部分结果的目录（默认：data_part）')
    parser.add_argument('-np', '--mpi_process_num', type=int, default=None,
                        help='MPI 进程数量（默认：自动检测）')
    parser.add_argument('-f', '--file_type', type=str, default='all',
                        choices=['probe', 'force', 'all'],
                        help='要处理的数据类型: probe, force 或 all (默认: all)')

    # 解析参数
    args = parser.parse_args()

    # 使用解析后的参数
    soln_dir = args.soln_dir
    part_data_dir = os.path.join(soln_dir, "data_part")  # part_data 目录
    merged_data_dir = os.path.join(soln_dir, "data_merged")  # merged_data 目录
    file_type = args.file_type
    mpi_process_num = args.mpi_process_num

    # 检查 soln_dir 是否存在
    if not os.path.exists(soln_dir):
        print(f"错误: 目录 '{soln_dir}' 不存在")
        return

    # 显示处理开始信息
    print(f"{'='*60}")
    print(f"开始处理 MPI 并行数据")
    print(f"{'='*60}")
    print(f"源目录: {soln_dir}")
    print(f"部分数据目录: {part_data_dir}")
    print(f"合并数据目录: {merged_data_dir}")
    print(f"目录清理: 确保merged_data不包含part数据，part_data不包含非part数据")

    # 创建主目录
    os.makedirs(part_data_dir, exist_ok=True)
    os.makedirs(merged_data_dir, exist_ok=True)

    # 根据指定的文件类型处理数据
    if file_type == 'all':
        data_types = ['probe', 'force']
    else:
        data_types = [file_type]

    print(f"\n处理的数据类型: {', '.join(data_types)}")

    all_stats = []
    for data_type in data_types:
        stats = process_data_type(soln_dir, part_data_dir, merged_data_dir, data_type, mpi_process_num)
        all_stats.append(stats)

    # 打印详细报告（如果启用了verbose或有关键信息需要显示）
    print_detailed_report(all_stats)

    # 汇总信息
    total_success = sum(stat['success_count'] for stat in all_stats)
    total_failure = sum(stat['failure_count'] for stat in all_stats)
    total_saved = sum(stat['saved_files'] for stat in all_stats)

    print(f"\n{'='*60}")
    print(f"处理完成！")
    print(f"  - 成功合并的数据集总数: {total_success}")
    print(f"  - 失败的数据集总数: {total_failure}")
    print(f"  - 保存的合并文件总数: {total_saved}")
    print(f"\n原始部分数据保存在: {part_data_dir}")
    print(f"合并数据保存在: {merged_data_dir}")

    # 最终目录检查
    print(f"\n目录纯净性检查:")
    for data_type in data_types:
        part_subdir = os.path.join(part_data_dir, f"{data_type}_data")
        merged_subdir = os.path.join(merged_data_dir, f"{data_type}_data")

        if os.path.exists(part_subdir):
            part_files = os.listdir(part_subdir)
            part_files = [f for f in part_files if '.part.' in f]
            non_part_files = [f for f in os.listdir(part_subdir) if '.part.' not in f]
            print(f"  {data_type}_data/part_data: {len(part_files)} 个part文件, {len(non_part_files)} 个非part文件")

        if os.path.exists(merged_subdir):
            merged_files = os.listdir(merged_subdir)
            part_files_in_merged = [f for f in merged_files if '.part.' in f]
            clean_files = [f for f in merged_files if '.part.' not in f]
            print(f"  {data_type}_data/merged_data: {len(clean_files)} 个合并文件, {len(part_files_in_merged)} 个part文件(已清理)")

    if total_failure > 0:
        print(f"\n注意: {total_failure} 个数据集不完整，已移回 {soln_dir} 目录")

    print(f"{'='*60}")

if __name__ == "__main__":
    main()
