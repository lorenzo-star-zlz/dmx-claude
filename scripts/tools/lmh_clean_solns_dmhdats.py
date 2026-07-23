#!/usr/bin/python3
import argparse
import os
import re

def get_folder_size(path):
    total = 0
    for filename in os.listdir(path):
        file_path = os.path.join(path, filename)
        if os.path.isfile(file_path):
            total += os.path.getsize(file_path)
    return total

def main():
    # 解析命令行参数
    parser = argparse.ArgumentParser(description='Delete .dmh.dat files based on specified IDs.')
    parser.add_argument('-s', '--source', required=True, help='Path to the source directory')
    parser.add_argument('-i', '--ids', help='IDs to delete (e.g., "5", "3-7", "1,4-6,9,11:2:21")')
    parser.add_argument('-c', '--check', action='store_true', help='Check and print ID range in the source directory')
    parser.add_argument('-l', '--last', type=int, help='Keep only the last N files')

    args = parser.parse_args()

    # 检查源目录是否存在
    if not os.path.exists(args.source):
        print(f"Error: Source directory '{args.source}' does not exist.")
        return
    print(f"Directory: {args.source}")

    if args.ids and args.last:
        print("Error: Cannot specify both '-i/--ids' and '-l/--last'. Choose one method.")
        return

    existing_ids = set()
    for filename in os.listdir(args.source):
        if filename.endswith('.dmh.dat'):
            match = re.search(r'\d+', filename)
            if match:
                file_id = int(match.group())
                existing_ids.add(file_id)

    if not existing_ids:
        print(f"Warning: No .dmh.dat files found in directory '{args.source}'.")
        return

    min_id = min(existing_ids)
    max_id = max(existing_ids)
    # 计算缺失的ID
    full_range = set(range(min_id, max_id + 1))
    missing_ids = sorted(full_range - existing_ids)


    # 如果用户选择检查模式，打印文件夹内的ID范围
    if args.check:
        # 计算并打印当前文件夹的总大小
        total_size = get_folder_size(args.source)
        if total_size >= 10**9:
            size_str = f"{total_size / (10**9):.2f} GB"
        elif total_size >= 10**6:
            size_str = f"{total_size / (10**6):.2f} MB"
        elif total_size >= 10**3:
            size_str = f"{total_size / (10**3):.2f} KB"
        else:
            size_str = f"{total_size} bytes"
        print(f"Total folder size: {size_str}")
        print(f"Found IDs: {sorted(existing_ids)}")
        print(f"Minimum ID: {min_id}")
        print(f"Maximum ID: {max_id}")
        if missing_ids:
            pass
            #print(f"Missing IDs in range: {missing_ids}")
        else:
            print("All IDs in the range are present.")
        return  # 检查模式下不执行删除操作


    # 如果用户没有选择检查模式，则继续执行删除操作
    if args.ids:
        # 解析目标ID范围
        target_ids = set()
        id_ranges = args.ids.split(',')
        for range_str in id_ranges:
            range_str = range_str.strip()  # 去除空格

            # 处理递增符号 (:)
            if ':' in range_str:
                try:
                    parts = list(map(int, range_str.split(':')))
                    if len(parts) == 2:
                        # 格式: start:end (步长默认为1)
                        start, end = parts
                        step = 1
                    elif len(parts) == 3:
                        # 格式: start:step:end
                        start, step, end = parts
                        if step == 0:
                            print(f"Warning: Step cannot be zero in '{range_str}'. Skipping this entry.")
                            continue
                    else:
                        print(f"Warning: Invalid increment format '{range_str}'. Use 'start:end' or 'start:step:end'. Skipping this entry.")
                        continue

                    # 生成递增序列
                    if step > 0:
                        current = start
                        while current <= end:
                            target_ids.add(current)
                            current += step
                    else:
                        current = start
                        while current >= end:
                            target_ids.add(current)
                            current += step

                except ValueError:
                    print(f"Warning: Invalid increment format '{range_str}'. Skipping this entry.")

            # 处理原有范围格式 (-)
            elif '-' in range_str:
                try:
                    start, end = map(int, range_str.split('-'))
                    target_ids.update(range(start, end + 1))
                except ValueError:
                    print(f"Warning: Invalid range format '{range_str}'. Skipping this entry.")

            # 处理单个数字
            else:
                try:
                    target_ids.add(int(range_str))
                except ValueError:
                    print(f"Warning: Invalid ID format '{range_str}'. Skipping this entry.")

        if not target_ids:
            print("Error: No valid IDs specified for deletion.")
            return
        else:
            print(f"Target IDs for deletion: {sorted(target_ids)}")

    if args.last:
        try:
            n = int(args.last)
            if n < 0:
                raise ValueError("Negative value not allowed")
        except (ValueError, TypeError):
            print(f"Invalid 'last' parameter: {args.last}")
            return

        all_ids = list(range(min_id, max_id +1))

        # 确保n不超过列表长度
        if n > len(all_ids):
            target_ids = set()
        else:
            target_ids = set(all_ids[:-n])

        if not target_ids:
            print("Error: No valid IDs specified for deletion.")
            return



    # 遍历文件夹并删除匹配的文件
    deleted_files = 0
    existing_files = set()
    for filename in os.listdir(args.source):
        if filename.endswith('.dmh.dat'):
            match = re.search(r'\d+', filename)
            if match:
                file_id = int(match.group())
                existing_files.add(file_id)
                # 检查是否需要删除
                if file_id in target_ids:
                    try:
                        os.remove(os.path.join(args.source, filename))
                        deleted_files += 1
                    except Exception as e:
                        print(f"Error deleting '{filename}': {str(e)}")

    # 删除后的反馈
    if deleted_files == 0:
        print("Warning: No files were deleted. None of the specified IDs matched existing files.")
    else:
        print(f"Successfully deleted {deleted_files} files.")
        # 打印删除后剩余的 ID
        remaining_ids = set()
        for filename in os.listdir(args.source):
            if filename.endswith('.dmh.dat'):
                match = re.search(r'\d+', filename)
                if match:
                    id = int(match.group())
                    remaining_ids.add(id)
        print(f"Target IDs for deletion: {sorted(target_ids)}")
        print(f"Remaining IDs after deletion: {sorted(remaining_ids)}")

    # 检查是否有要删除的ID不存在于文件夹中
    non_existent_ids = target_ids - existing_files
    if non_existent_ids:
        print(f"Warning: The following IDs were specified but not found in the directory: {non_existent_ids}")

    # 计算并打印当前文件夹的总大小
    total_size = get_folder_size(args.source)
    if total_size >= 10**9:
        size_str = f"{total_size / (10**9):.2f} GB"
    elif total_size >= 10**6:
        size_str = f"{total_size / (10**6):.2f} MB"
    elif total_size >= 10**3:
        size_str = f"{total_size / (10**3):.2f} KB"
    else:
        size_str = f"{total_size} bytes"

    print(f"Total folder size: {size_str}")


if __name__ == "__main__":
    main()
