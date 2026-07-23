#!/usr/bin/python3
# -*- coding: utf-8 -*-
import pandas as pd
import re
import os
import argparse
import subprocess
import tempfile
import shutil
from pathlib import Path
import warnings
warnings.filterwarnings('ignore')

def is_remote_path(path):
    """判断路径是否为远程路径（格式：user@node:/path）"""
    return re.match(r'^[\w]+@[\w\d]+:.+$', path) is not None

def pull_or_copy_probe_csv(target_paths, local_temp_dir):
    """
    兼容拉取（远程）/复制（本地）.probe.csv文件
    新增逻辑：先获取目录中dmh.dat的最大时间戳，仅处理时间戳≤该值的probe.csv
    target_paths: 路径列表（支持本地/远程混合，格式如 ["ps@node022:/data2/xxx", "/data2/yyy"]）
    local_temp_dir: 本地临时目录路径
    """
    processed_files = []
    # 预编译正则：匹配.probe.csv文件
    probe_file_pattern = re.compile(r'.*\.probe\.csv$', re.IGNORECASE)
    # 匹配dmh.dat文件的时间戳正则
    dmh_time_pattern = re.compile(r'\-([-+]?\d+\.\d+)\.dmh\.dat$')

    for idx, target_path in enumerate(target_paths):
        # 区分远程/本地路径，提取基础信息
        if is_remote_path(target_path):
            is_remote = True
            node_name = target_path.split('@')[1].split(':')[0]
            base_dir = target_path.split(':')[1]
            ssh_user_node = target_path.split(':')[0]
        else:
            is_remote = False
            node_name = "local"
            base_dir = target_path
            ssh_user_node = None

        # 创建批次+节点专属临时目录（保证续算顺序）
        batch_temp_dir = Path(local_temp_dir) / f"cfd_run_{idx+1}" / node_name
        batch_temp_dir.mkdir(parents=True, exist_ok=True)

        # ========== 第一步：获取当前目录下dmh.dat的最大时间戳 ==========
        max_dmh_timestamp = None
        dmh_files = []

        try:
            if is_remote:
                # 远程：通过ssh ls获取dmh.dat列表
                ssh_ls_cmd = [
                    'ssh', ssh_user_node,
                    f"ls {base_dir}/*.dmh.dat 2>/dev/null"
                ]
                ls_result = subprocess.run(
                    ssh_ls_cmd, check=True, stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, text=True
                )
                dmh_files = ls_result.stdout.strip().split('\n') if ls_result.stdout else []
            else:
                # 本地：直接遍历dmh.dat文件
                dmh_files = [str(f) for f in Path(base_dir).glob("*.dmh.dat")]

            dmh_files = [f.strip() for f in dmh_files if f.strip()]

            # 提取dmh.dat时间戳并找最大值
            for dmh_file in dmh_files:
                dmh_filename = os.path.basename(dmh_file)
                match = dmh_time_pattern.search(dmh_filename)
                if match:
                    timestamp = float(match.group(1))
                    if max_dmh_timestamp is None or timestamp > max_dmh_timestamp:
                        max_dmh_timestamp = timestamp

            if max_dmh_timestamp is not None:
                print(f"  {'远程' if is_remote else '本地'} 目录 {target_path} 中dmh.dat最大时间戳: {max_dmh_timestamp:.12f}")
            else:
                print(f"  {'远程' if is_remote else '本地'} 目录 {target_path} 中未找到有效dmh.dat文件，将处理所有probe.csv")
        except Exception as e:
            print(f"  获取 {target_path} dmh.dat列表失败: {str(e)}，将处理所有probe.csv")

        # ========== 第二步：筛选符合条件的probe.csv文件 ==========
        probe_files_to_process = []
        try:
            if is_remote:
                # 远程：列出probe.csv文件
                ssh_probe_ls_cmd = [
                    'ssh', ssh_user_node,
                    f"ls {base_dir}/*.probe.csv 2>/dev/null"
                ]
                probe_ls_result = subprocess.run(
                    ssh_probe_ls_cmd, check=True, stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, text=True
                )
                probe_files = probe_ls_result.stdout.strip().split('\n') if probe_ls_result.stdout else []
            else:
                # 本地：遍历probe.csv文件
                probe_files = [str(f) for f in Path(base_dir).glob("*.probe.csv")]

            probe_files = [f.strip() for f in probe_files if f.strip()]

            # 过滤probe.csv：仅保留时间戳≤max_dmh_timestamp的文件
            for probe_file in probe_files:
                probe_filename = os.path.basename(probe_file)
                if max_dmh_timestamp is None:
                    probe_files_to_process.append(probe_file)
                else:
                    probe_match = re.search(r'\-([-+]?\d+\.\d+)\.probe\.csv$', probe_filename)
                    if probe_match:
                        probe_timestamp = float(probe_match.group(1))
                        if probe_timestamp <= max_dmh_timestamp:
                            probe_files_to_process.append(probe_file)
                        else:
                            print(f"  跳过 {probe_filename} (时间戳 {probe_timestamp} > dmh.dat最大时间戳 {max_dmh_timestamp})")
        except Exception as e:
            print(f"  过滤 {target_path} probe.csv失败: {str(e)}，将处理所有probe.csv")
            probe_files_to_process = probe_files if 'probe_files' in locals() else []

        if not probe_files_to_process:
            print(f"  {'远程' if is_remote else '本地'} 目录 {target_path} 无符合条件的probe.csv文件，跳过")
            continue

        # ========== 第三步：拉取（远程）/复制（本地）probe.csv ==========
        print(f"\n  开始{'拉取' if is_remote else '复制'} {target_path} 符合条件的.probe.csv文件（共{len(probe_files_to_process)}个）...")
        try:
            if is_remote:
                # 远程：scp拉取
                scp_cmd = ['scp'] + probe_files_to_process + [str(batch_temp_dir) + "/"]
                subprocess.run(scp_cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            else:
                # 本地：copy复制
                for probe_file in probe_files_to_process:
                    src = Path(probe_file)
                    dst = batch_temp_dir / src.name
                    shutil.copy2(src, dst)

            # 收集处理成功的文件
            batch_probe_files = [f for f in batch_temp_dir.glob("*.probe.csv") if probe_file_pattern.match(f.name)]
            processed_files.extend(batch_probe_files)
            print(f"  {'拉取' if is_remote else '复制'} 完成: {target_path} -> {batch_temp_dir} (成功{len(batch_probe_files)}个.probe.csv文件)")
        except Exception as e:
            error_msg = str(e.stderr) if is_remote and hasattr(e, 'stderr') else str(e)
            print(f"  {'拉取' if is_remote else '复制'} 失败: {target_path} | 错误信息: {error_msg}")

    return local_temp_dir, processed_files

def extract_physical_time(file_name):
    """
    从CFD文件名中提取物理时间（适配格式：527-0.052700001746.probe.csv）
    返回：物理时间（float），提取失败返回None
    """
    try:
        time_pattern = re.compile(r'\-([-+]?\d+\.\d+)\.probe\.csv$')
        match = time_pattern.search(file_name)
        if match:
            return float(match.group(1))
        else:
            print(f"️  无法从文件名 {file_name} 提取物理时间，跳过")
            return None
    except Exception as e:
        print(f"️  提取 {file_name} 物理时间失败: {e}，跳过")
        return None

def split_merge_cfd_continuous(target_dirs, tag_id, chunksize=100000):
    """
    核心逻辑：处理CFD续算文件（兼容本地/远程），实现物理时间连续拼接
    target_dirs: 续算目录列表（按续算顺序传入，支持本地/远程混合）
    """
    # 1. 创建本地临时目录（存储拉取/复制的.probe.csv）
    local_temp_dir = Path(tempfile.mkdtemp(prefix="cfd_probe_continuous_"))
    print(f"\n  本地临时目录（处理完成后自动删除）: {local_temp_dir}")

    # 2. 拉取/复制所有目标目录的.probe.csv
    temp_dir, processed_files = pull_or_copy_probe_csv(target_dirs, local_temp_dir)
    if not processed_files:
        print("\n  无有效处理的.probe.csv文件，终止处理")
        shutil.rmtree(local_temp_dir)  # 空临时目录也删除
        return

    # 3. 预处理：按续算批次分组，提取物理时间，筛选有效文件
    run_batch_files = {}
    for batch_idx, target_dir in enumerate(target_dirs):
        batch_key = batch_idx + 1
        batch_file_paths = [f for f in processed_files if f.parent.parent.name == f"cfd_run_{batch_key}"]
        batch_valid_files = []

        for file_path in batch_file_paths:
            phys_time = extract_physical_time(file_path.name)
            if phys_time is not None:
                batch_valid_files.append( (file_path, phys_time) )

        batch_valid_files.sort(key=lambda x: x[1])
        run_batch_files[batch_key] = batch_valid_files
        print(f"\n  续算批次 {batch_key} 有效文件: {len(batch_valid_files)} 个（已按物理时间排序）")

    # 4. 计算各批次的时间偏移量（实现续算后时间连续）
    batch_time_offsets = {1: 0.0}
    max_phys_time_prev_batch = None

    for batch_key in sorted(run_batch_files.keys()):
        current_batch_files = run_batch_files[batch_key]
        if not current_batch_files:
            continue

        if batch_key == 1:
            max_phys_time_prev_batch = max([f[1] for f in current_batch_files])
            print(f"  第1批次（初始计算）最大物理时间: {max_phys_time_prev_batch:.12f} s")
            continue

        min_phys_time_current_batch = min([f[1] for f in current_batch_files])
        time_offset = max_phys_time_prev_batch - min_phys_time_current_batch
        batch_time_offsets[batch_key] = time_offset
        current_batch_max_time = max([f[1] for f in current_batch_files]) + time_offset
        max_phys_time_prev_batch = current_batch_max_time

        print(f"  第{batch_key}批次（续算）时间偏移量: {time_offset:.12f} s")
        print(f"  第{batch_key}批次续算后最大物理时间: {max_phys_time_prev_batch:.12f} s")

    # 5. 批量处理所有文件，应用时间偏移，收集数据
    point_data = {}
    file_pattern = re.compile(r'\d+')

    for batch_key in sorted(run_batch_files.keys()):
        current_batch_files = run_batch_files[batch_key]
        time_offset = batch_time_offsets.get(batch_key, 0.0)
        if not current_batch_files:
            continue

        print(f"\n===== 处理第{batch_key}批次文件 =====")
        for file_path, original_phys_time in current_batch_files:
            file_name = file_path.name
            file_num_match = file_pattern.search(file_name)
            if not file_num_match:
                print(f"  跳过 {file_name} - 无数字后缀")
                continue
            file_number = file_num_match.group()

            # 读取文件（分块读取大文件）
            dtype_spec = {'tag_id': int, 'point_id': int, 'file_number': int}
            try:
                header = pd.read_csv(file_path, nrows=0).columns
                cols_to_keep = header[:-1] if len(header) > 0 else header

                df_chunks = []
                for chunk in pd.read_csv(
                    file_path, dtype=dtype_spec, usecols=cols_to_keep, chunksize=chunksize
                ):
                    chunk_filtered = chunk[chunk['tag_id'] == tag_id].copy()
                    if not chunk_filtered.empty:
                        df_chunks.append(chunk_filtered)

                if not df_chunks:
                    print(f"  {file_name} 无 tag_id={tag_id} 数据，跳过")
                    continue
                df_filtered = pd.concat(df_chunks, ignore_index=True)

            except Exception as e:
                print(f"  读取 {file_name} 失败: {e}")
                continue

            # 应用时间偏移，生成连续的物理时间
            df_filtered['original_physical_time'] = original_phys_time
            df_filtered['continuous_physical_time'] = original_phys_time + time_offset
            df_filtered['file_number'] = int(file_number)
            df_filtered['cfd_run_batch'] = batch_key

            # 按point_id分组存入全局数据
            for point_id, group in df_filtered.groupby('point_id'):
                if point_id not in point_data:
                    point_data[point_id] = []
                point_data[point_id].append(group)

    # 6. 确定输出目录（最后一个指定路径）
    last_target_path = target_dirs[-1]
    # 处理远程路径：取远程目录部分；本地路径直接用
    if is_remote_path(last_target_path):
        output_dir = Path(last_target_path.split(':')[1]) / "CFD_Probe_Continuous_Time"
    else:
        output_dir = Path(last_target_path) / "CFD_Probe_Continuous_Time"
    output_dir.mkdir(exist_ok=True)

    # 7. 合并数据并保存
    print(f"\n===== 开始合并所有批次数据，生成连续物理时间文件 =====")
    print(f"  最终输出目录: {output_dir}")
    for point_id, data_list in point_data.items():
        combined_df = pd.concat(data_list, ignore_index=True)
        combined_df = combined_df.sort_values(by='continuous_physical_time', ignore_index=True)
        output_file = output_dir / f"tagID_{tag_id}-point_{point_id}_continuous_time.csv"
        combined_df.to_csv(output_file, index=False, mode='w', encoding='utf-8')
        print(f"合并完成: {output_file} (总行数: {len(combined_df)}, 时间范围: {combined_df['continuous_physical_time'].min():.12f} - {combined_df['continuous_physical_time'].max():.12f} s)")

    # 8. 清理临时文件（核心：处理完成后删除所有临时文件）
    try:
        shutil.rmtree(local_temp_dir)
        print(f"\n  临时文件已全部删除: {local_temp_dir}")
    except Exception as e:
        print(f"\n  临时文件删除失败: {str(e)}，请手动删除: {local_temp_dir}")

    # 9. 输出总结信息
    print(f"\n  所有CFD续算文件处理完成！")
    print(f"  最终输出目录: {output_dir}")
    print(f"  输出文件中 'continuous_physical_time' 列为连续拼接后的物理时间，可直接用于后续CFD分析")

def main():
    parser = argparse.ArgumentParser(description="CFD Probe.csv 多批次续算合并（支持本地/远程路径+自动清理临时文件）")
    parser.add_argument("-r", "--remote", required=True, nargs='+',
                        help="CFD续算目录列表（按续算顺序传入，空格分隔，支持本地路径如/data2/run1 或远程路径如ps@node022:/data2/run2）")
    parser.add_argument("-i", "--tagid", required=True, type=int, help="Target tag_id to filter")
    parser.add_argument("-c", "--chunksize", type=int, default=100000,
                        help="Chunk size for reading large .probe.csv files (default: 100000 rows)")

    args = parser.parse_args()

    # 执行CFD续算合并逻辑
    split_merge_cfd_continuous(args.remote, args.tagid, args.chunksize)

if __name__ == "__main__":
    main()
