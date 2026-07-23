#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""
IntegrateOut 数据合并与可视化工具
使用方法: python integrate_plot.py -name IntegrateOut -s /path/to/directory
功能: 合并指定目录下所有以IntegrateOut.csv结尾的文件，并为每个参数生成可视化图表
"""

import os
import re
import argparse
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from glob import glob
import matplotlib as mpl

def parse_arguments():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(description='IntegrateOut 数据合并与可视化工具')
    parser.add_argument('-name', type=str, required=True,
                        help='文件名前缀 (例如: IntegrateOut)')
    parser.add_argument('-s', type=str, required=True,
                        help='数据文件所在目录路径')
    return parser.parse_args()

def find_integrate_files(directory, prefix):
    """查找指定目录下所有以指定前缀结尾的CSV文件"""
    pattern = os.path.join(directory, f'*{prefix}.csv')
    files = glob(pattern)

    if not files:
        print(f"错误: 在目录 {directory} 中未找到以 {prefix}.csv 结尾的文件")
        exit(1)

    print(f"找到 {len(files)} 个数据文件:")
    for file in files:
        print(f"  - {file}")

    return files

def extract_id_from_filename(filename):
    """从文件名中提取ID号"""
    # 匹配文件名模式: [数字]-IntegrateOut.csv
    match = re.match(r'(\d+)-', os.path.basename(filename))
    if match:
        return int(match.group(1))
    else:
        print('切换处理方式')
        match = re.match(r'(\d+)_', os.path.basename(filename))
        #print(f"警告: 无法从文件名 {filename} 中提取ID号，跳过该文件")
        return  int(match.group(1)) #int(match.group(1))None

def load_and_process_files(files):
    """加载并处理所有数据文件"""
    all_data = []

    for file in files:
        # 提取ID号
        file_id = extract_id_from_filename(file)
        if file_id is None:
            continue

        try:
            # 读取CSV文件
            df = pd.read_csv(file)

            # 确保每个文件只有一行数据
            if len(df) != 1:
                print(f"警告: 文件 {file} 包含 {len(df)} 行数据，预期1行，跳过该文件")
                continue

            # 添加ID列
            df['ID'] = file_id
            all_data.append(df)

            print(f"已加载文件 {file} (ID: {file_id})")

        except Exception as e:
            print(f"错误: 处理文件 {file} 时出错 - {str(e)}")

    if not all_data:
        print("错误: 没有成功加载任何数据文件")
        exit(1)

    # 合并所有数据并按ID排序
    combined_df = pd.concat(all_data, ignore_index=True)
    combined_df = combined_df.sort_values('ID').reset_index(drop=True)

    print(f"\n成功合并 {len(combined_df)} 个数据文件")
    print(f"ID范围: {combined_df['ID'].min()} - {combined_df['ID'].max()}")

    return combined_df

def create_output_directory(base_dir):
    """创建输出目录"""
    output_dir = os.path.join(base_dir, 'integrate_plots')
    os.makedirs(output_dir, exist_ok=True)
    print(f"\n图表将保存到: {output_dir}")
    return output_dir

def plot_parameters(df, output_dir):
    """为每个参数创建可视化图表"""
    # 获取除ID列外的所有参数列
    parameter_columns = [col for col in df.columns if col != 'ID']

    print(f"\n开始生成 {len(parameter_columns)} 个参数的可视化图表...")

    # 设置中文字体支持
    try:
        plt.rcParams["font.family"] = ["SimHei", "WenQuanYi Micro Hei", "Heiti TC"]
    except:
        print("警告: 无法设置中文字体，图表中的中文可能无法正确显示")

    # 设置图表风格
    mpl.style.use('seaborn-v0_8-whitegrid')

    for column in parameter_columns:
        try:
            plt.figure(figsize=(10, 6))

            # 绘制折线图
            plt.plot(df['ID'], df[column], marker='o', linestyle='-', linewidth=2, markersize=8)

            # 设置图表标题和标签
            plt.title(f'{column} - ID', fontsize=16)
            plt.xlabel('ID_dmh.dat', fontsize=14)
            plt.ylabel(f'{column} ', fontsize=14)

            # 设置网格和刻度
            plt.grid(True, linestyle='--', alpha=0.7)
            plt.xticks(fontsize=12)
            plt.yticks(fontsize=12)

            # 添加数据点标签
            #for i, (x, y) in enumerate(zip(df['ID'], df[column])):
            #    plt.annotate(f'{y:.4g}', (x, y), textcoords="offset points",
            #                xytext=(0,10), ha='center', fontsize=10)

            # 调整布局
            plt.tight_layout()

            # 保存图表
            output_file = os.path.join(output_dir, f'{column}_vs_ID.png')
            plt.savefig(output_file, dpi=300, bbox_inches='tight')
            plt.close()

            print(f"已生成图表: {output_file}")

        except Exception as e:
            print(f"错误: 生成 {column} 参数图表时出错 - {str(e)}")

    print(f"\n图表生成完成! 共生成 {len(parameter_columns)} 个图表")

def save_combined_data(df, output_dir):
    """保存合并后的数据到CSV文件"""
    output_file = os.path.join(output_dir, 'combined_integrate_data.csv')
    df.to_csv(output_file, index=False)
    print(f"\n合并后的数据已保存到: {output_file}")

def main():
    """主函数"""
    print("="*60)
    print("IntegrateOut 数据合并与可视化工具")
    print("="*60)

    # 解析命令行参数
    args = parse_arguments()

    # 查找数据文件
    files = find_integrate_files(args.s, args.name)

    # 加载并处理数据
    combined_df = load_and_process_files(files)

    # 创建输出目录
    output_dir = create_output_directory(args.s)

    # 保存合并后的数据
    save_combined_data(combined_df, output_dir)

    # 生成可视化图表
    plot_parameters(combined_df, output_dir)

    print("\n" + "="*60)
    print("处理完成!")
    print("="*60)

if __name__ == "__main__":
    main()
