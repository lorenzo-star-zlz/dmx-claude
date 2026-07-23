#!/usr/bin/python3

import pandas as pd
import os
import argparse


def find_folders_from_post_dir(input_dir):
    """
    根据输入目录找到所有相关文件夹
    """
    # 确保是绝对目录
    input_dir = os.path.abspath(input_dir)

    # 获取目标目录（输入目录的上级目录）
    target_dir = os.path.dirname(input_dir)

    # 获取输入目录的名称
    folder_name = os.path.basename(input_dir)

    # 从目录名称中去掉最后5个字符作为搜索字符串
    search_string = folder_name[:-5] if len(folder_name) > 5 else folder_name

    print(f"目标目录: {target_dir}")
    print(f"搜索字符串: '{search_string}'")

    # 在目标目录中查找所有包含搜索字符串的文件夹
    if os.path.isdir(target_dir):
        # 列出所有包含搜索字符串的文件夹
        all_folders = []
        for item in os.listdir(target_dir):
            item_path = os.path.join(target_dir, item)
            if os.path.isdir(item_path) and search_string in item:
                all_folders.append(item_path)

        # 按名称排序
        all_folders.sort()

        if not all_folders:
            print(f"警告: 在 {target_dir} 中未找到包含 '{search_string}' 的文件夹")
        else:
            print(f"找到 {len(all_folders)} 个文件夹:")
            for i, dir_path in enumerate(all_folders, 1):
                print(f"  {i}. {os.path.basename(dir_path)}")

    else:
        print(f"错误: 目标目录 '{target_dir}' 不存在或不是目录")
        all_folders = []

    return all_folders


def combine_files_for_type(folder_list, filename, output_folder):
    """
    合并指定文件类型的所有文件

    参数:
        folder_list: 文件夹列表
        filename: 要处理的文件名
        output_folder: 输出目录

    返回:
        output_path: 输出文件的完整路径
        combined_data: 合并后的DataFrame
    """
    print(f"\n正在处理: {filename}")

    # 初始化一个空的DataFrame用于合并数据
    combined_data = pd.DataFrame()
    processed_count = 0

    # 循环处理每个文件夹
    for folder in folder_list:
        # 获取当前文件夹下所有以指定文件名开头的CSV文件
        folder_files = []
        try:
            for file in os.listdir(folder):
                if file.startswith(filename):
                    folder_files.append(os.path.join(folder, file))
        except:
            print(f"  警告: 无法读取文件夹 {os.path.basename(folder)} 中的文件")
            continue

        # 如果没有找到文件，跳过该文件夹
        if not folder_files:
            continue

        # 按文件名排序
        folder_files.sort()

        # 循环处理每个文件
        for file_path in folder_files:
            try:
                # 读取当前文件
                current_data = pd.read_csv(file_path)

                # 如果是第一个文件，直接添加到合并数据
                if combined_data.empty:
                    combined_data = current_data
                else:
                    # 获取上一个文件的最后一个时间
                    last_time = combined_data['physical time'].iloc[-1]

                    # 更新当前文件的时间列
                    current_data['physical time'] += last_time

                    # 添加到合并数据
                    combined_data = pd.concat([combined_data, current_data], ignore_index=True)

                processed_count += 1
                print(f"  已处理: {os.path.basename(file_path)}")

            except Exception as e:
                print(f"  处理文件 {os.path.basename(file_path)} 时出错: {e}")
                continue

    # 检查是否有数据被合并
    if combined_data.empty:
        print(f"警告: {filename} 没有找到任何数据")
        return None, None

    print(f"  总计处理了 {processed_count} 个文件")

    # 生成输出文件名（去掉扩展名，加上combined_前缀）
    base_name = os.path.splitext(filename)[0]
    output_filename = f"combined_{base_name}.csv"
    output_path = os.path.join(output_folder, output_filename)

    # 保存合并后的数据
    combined_data.to_csv(output_path, index=False)

    print(f"  合并完成! 结果保存到: {output_path}")
    print(f"  总数据行数: {len(combined_data)}")
    print(f"  总时间跨度: {combined_data['physical time'].iloc[-1]}")

    return output_path, combined_data


# 使用示例
if __name__ == "__main__":

    # 设置命令行参数
    parser = argparse.ArgumentParser(
        description='合并多个文件夹中的报告文件',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  # 基本用法: 处理单个文件，保存到默认位置（最后一个文件夹）
  %(prog)s -s /data2/lmh/Post_solns_stg35_P135_yp20_cfxInit_B -f TurboReport.csv

  # 处理多个文件，保存到默认位置
  %(prog)s -s /data2/lmh/Post_solns_stg35_P135_yp20_cfxInit_B -f TurboReport.csv,abc.csv,def.csv

  # 处理多个文件，指定输出目录
  %(prog)s -s /data2/lmh/Post_solns_stg35_P135_yp20_cfxInit_B -f TurboReport.csv,abc.csv -o ./results

  # 使用相对路径，指定输出目录
  %(prog)s -s ./Post_solns_stg35_P135_yp20_cfxInit_B -f result.csv -o ./output

  # 复杂示例: 处理多个文件类型并保存到指定目录
  %(prog)s -s /data2/lmh/Post_solns_stg35_P135_yp20_cfxInit_B -f TurboReport.csv,PressureData.csv,FlowRate.csv -o ./combined_results

功能说明:
  1. 根据-s参数指定的目录，自动查找所有相关的文件夹
  2. 合并每个文件夹中指定的CSV文件
  3. 自动更新物理时间列，确保时间连续性
  4. 结果保存为 combined_原文件名.csv
  5. 默认输出到最后一个找到的文件夹，或通过-o指定输出目录
        """
    )

    parser.add_argument('-s', '--source', type=str, required=True,
                       help='参考目录路径，用于确定搜索字符串和目标目录\n'
                            '例如: /data2/lmh/Post_solns_stg35_P135_yp20_cfxInit_B')

    parser.add_argument('-f', '--files', type=str, required=True,
                       help='要处理的报告文件名，多个文件用逗号分隔\n'
                            '例如: TurboReport.csv,abc.csv,def.csv\n'
                            '注意: 程序会查找所有以这些文件名开头的CSV文件')

    parser.add_argument('-o', '--output', type=str,
                       help='输出目录，如果指定则保存到此目录\n'
                            '例如: ./results 或 /data2/lmh/combined_output\n'
                            '如果不指定，默认保存到最后一个找到的文件夹')

    # 解析参数
    args = parser.parse_args()

    print("="*60)
    print("开始合并报告文件")
    print("="*60)

    # 根据参考目录找到所有相关文件夹
    all_folders = find_folders_from_post_dir(args.source)

    if not all_folders:
        print("\n未找到符合条件的文件夹，程序退出。")
        exit(1)

    # 解析要处理的文件名列表
    file_list = [f.strip() for f in args.files.split(',')]
    print(f"要处理的文件: {', '.join(file_list)}")

    # 确定输出目录
    if args.output:
        # 如果指定了输出目录，使用指定目录
        output_dir = args.output
        # 如果目录不存在，创建它
        if not os.path.exists(output_dir):
            os.makedirs(output_dir, exist_ok=True)
            print(f"创建输出目录: {output_dir}")
    else:
        # 否则使用最后一个文件夹作为输出目录
        output_dir = all_folders[-1]

    print(f"输出目录: {output_dir}")

    # 对每个文件类型进行处理
    for filename in file_list:
        output_path, combined_data = combine_files_for_type(all_folders, filename, output_dir)
        if output_path and combined_data is not None:
            print(f"  {filename} 处理完成")

    print("\n" + "="*60)
    print("所有文件处理完成!")
    print("="*60)
