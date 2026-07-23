#!/usr/bin/python3
import pandas as pd
import re
import os
import argparse
from pathlib import Path
import warnings
warnings.filterwarnings('ignore')

def parse_range_str(range_str):
    """
    解析形如 1,2,3,10-25 的字符串为整数列表
    支持：单个值、逗号分隔、短横线范围
    """
    result = []
    # 按逗号分割所有片段
    parts = range_str.split(',')
    for part in parts:
        part = part.strip()
        if not part:
            continue
        # 处理范围（如 10-25）
        if '-' in part:
            try:
                start, end = part.split('-', 1)
                start = int(start.strip())
                end = int(end.strip())
                # 生成范围列表（包含起止）
                result.extend(range(start, end + 1))
            except ValueError:
                raise ValueError(f"无效的范围格式: {part}，请使用 数字-数字 格式（如10-25）")
        # 处理单个值
        else:
            try:
                result.append(int(part))
            except ValueError:
                raise ValueError(f"无效的数值: {part}，请输入整数")
    # 去重并排序（保证顺序）
    result = sorted(list(set(result)))
    if not result:
        raise ValueError("未解析到任何有效的point_id")
    return result

def split_merge_optimized(source_dir, tag_id=None, point_ids=None):
    # 校验参数：必须指定tag_id或point_ids中的一个
    if tag_id is None and point_ids is None:
        print("Error: Must specify either tag_id (-i) or point_id (-p)!")
        return
    if tag_id is not None and point_ids is not None:
        print("Warning: Both tag_id and point_id are specified, will process point_id first!")
        tag_id = None  # 优先处理point_id

    source_path = Path(source_dir)
    # 预处理：批量获取所有probe文件，过滤无效文件
    probe_files = list(source_path.glob("*.probe.csv"))
    if not probe_files:
        print("No .probe.csv files found in source directory!")
        return

    # 预定义数据存储结构（避免频繁字典操作）
    point_data = {}
    file_pattern = re.compile(r'\d+')  # 预编译正则，提升匹配效率

    # 批量读取+向量化处理（核心优化）
    for file_path in probe_files:
        file_name = file_path.name
        # 提取文件编号（优化正则匹配）
        file_num_match = file_pattern.search(file_name)
        if not file_num_match:
            print(f"Skipping {file_name} - no numeric suffix found")
            continue
        file_number = file_num_match.group()

        # 读取文件时指定dtype，减少内存占用+提升速度
        dtype_spec = {
            'tag_id': int,
            'point_id': int,
            'file_number': int  # 提前指定，避免后续类型转换
        }

        # ========== 修复：先获取列名，再筛选跳过最后一列 ==========
        try:
            # 第一步：仅读取列名（不加载数据），避免内存占用
            header = pd.read_csv(file_path, nrows=0).columns
            # 第二步：定义要保留的列（跳过最后一列）
            cols_to_keep = header[:-1] if len(header) > 0 else header
            # 第三步：读取数据（仅保留指定列）
            df = pd.read_csv(
                file_path,
                dtype=dtype_spec,
                usecols=cols_to_keep  # 使用预筛选的列名列表
            )
        except Exception as e:
            print(f"Error reading {file_name}: {e}")
            continue

        # 核心逻辑：根据指定的参数筛选数据
        if point_ids is not None:
            # 筛选指定point_id列表的数据（向量化）
            df_filtered = df[df['point_id'].isin(point_ids)].copy()
            filter_tip = f"point_ids={point_ids}"
        else:
            # 原逻辑：筛选指定tag_id的数据
            df_filtered = df[df['tag_id'] == tag_id].copy()
            filter_tip = f"tag_id={tag_id}"

        if df_filtered.empty:
            print(f"No data with {filter_tip} in {file_name}. Skipping.")
            continue

        # 添加文件编号（向量化操作）
        df_filtered['file_number'] = int(file_number)

        # 按point_id分组，批量存入（避免逐行循环）
        for pid, group in df_filtered.groupby('point_id'):
            if pid not in point_data:
                point_data[pid] = []
            point_data[pid].append(group)

    # 输出目录预处理
    output_dir = source_path / "GPU_Probe"
    output_dir.mkdir(exist_ok=True)

    # 批量合并+排序+保存（优化内存使用）
    if not point_data:
        print(f"No data found with {filter_tip} in all files!")
        return

    for pid, data_list in point_data.items():
        # 一次性concat所有数据（避免多次concat）
        combined_df = pd.concat(data_list, ignore_index=True)
        # 排序（向量化操作）
        combined_df = combined_df.sort_values(by='file_number', ignore_index=True)
        # 输出文件路径：根据筛选条件调整命名
        if point_ids is not None:
            output_file = output_dir / f"point_{pid}-tagID_{combined_df['tag_id'].iloc[0]}.csv"
        else:
            output_file = output_dir / f"tagID_{tag_id}-point_{pid}.csv"
        # 快速保存（禁用索引，减少IO）
        combined_df.to_csv(output_file, index=False, mode='w', encoding='utf-8')
        print(f"Processed point_id {pid} -> {output_file}")

    print("Processing completed (optimized version).")

def main():
    parser = argparse.ArgumentParser(description="Split gpu.probe.csv by tag_id or point_id (Optimized for large data)")
    parser.add_argument("-s", "--source", required=True, help="Source directory path")
    parser.add_argument("-i", "--tagid", type=int, help="Target tag_id to filter (mutually exclusive with -p)")
    parser.add_argument("-p", "--pointid", type=str, help="Target point_id(s) to filter (support 1,2,3 or 10-25 or mix like 1,2,10-25)")
    # 新增可选参数：分块大小（应对超大规模数据）
    parser.add_argument("-c", "--chunksize", type=int, default=100000,
                        help="Chunk size for reading large files (default: 100000 rows)")

    args = parser.parse_args()

    # 校验参数：必须指定其中一个，且不能同时指定（严格互斥）
    if (args.tagid is None and args.pointid is None) or (args.tagid is not None and args.pointid is not None):
        parser.error("Must specify EXACTLY one of --tagid (-i) or --pointid (-p)")

    abs_source = os.path.abspath(args.source)
    point_ids = None

    # 解析point_id参数
    if args.pointid is not None:
        try:
            point_ids = parse_range_str(args.pointid)
            print(f"Parsed point_ids: {point_ids}")
        except ValueError as e:
            parser.error(f"Invalid pointid format: {e}")

    # 执行优化后的处理函数
    split_merge_optimized(abs_source, args.tagid, point_ids)
    print("Done!")

if __name__ == "__main__":
    main()
