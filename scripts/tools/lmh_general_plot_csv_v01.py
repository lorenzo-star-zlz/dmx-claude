#!/usr/bin/python3

import pandas as pd
import matplotlib.pyplot as plt
import argparse
import os
import numpy as np
import glob

def plot_columns(df, columns_to_plot, x_column='physical time', avg_window=None, output_prefix=""):
    """
    绘制指定列的图表
    """
    if x_column not in df.columns:
        print(f"错误: x轴列 '{x_column}' 不存在!")
        return

    if avg_window is not None and avg_window > 0:
        avg_info = f" (last {avg_window} data)" if avg_window <= len(df) else f" (all {len(df)} data)"
    else:
        avg_info = f" (all {len(df)} data)"

    for col in columns_to_plot:
        if col not in df.columns:
            print(f"警告: 列 '{col}' 不存在，跳过...")
            continue

        if col == x_column:
            continue

        if avg_window is not None and avg_window > 0:
            mean_value = df[col].tail(avg_window).mean()
        else:
            mean_value = df[col].mean()

        plt.figure(figsize=(12, 7))
        plt.plot(df[x_column], df[col], marker='o', linestyle='-',
                linewidth=1.5, markersize=4, color='blue', alpha=0.7)

        if avg_window is not None and avg_window > 0 and avg_window <= len(df):
            highlight_start = max(0, len(df) - avg_window)
            plt.axvspan(df[x_column].iloc[highlight_start], df[x_column].iloc[-1],
                       alpha=0.2, color='yellow', label='average area')

        plt.axhline(y=mean_value, color='red', linestyle='--',
                   linewidth=2, alpha=0.8,
                   label=f'Mean{avg_info} = {mean_value:.6f}')

        title = f'{col} vs {x_column}'
        if avg_window:
            title += f' (last {avg_window} data average)'
        plt.title(title, fontsize=16, fontweight='bold')
        plt.xlabel(x_column, fontsize=12)
        plt.ylabel(col, fontsize=12)

        plt.grid(True, alpha=0.3)
        plt.legend(fontsize=10, loc='best')
        plt.tight_layout()

        # 文件命名处理：加入 output_prefix 防止同名列在不同文件间覆盖
        safe_col = col.replace('/', '_').replace('\\', '_').replace(':', '_')
        filename = f"{output_prefix}_{safe_col}" if output_prefix else safe_col
        if avg_window:
            filename += f'_avg{avg_window}'
        filename += '.png'

        plt.savefig(filename, dpi=300, bbox_inches='tight')
        print(f"  -> 已保存图表: {filename}")
        plt.close()

def process_single_file(file_path, args):
    """处理单个CSV文件的逻辑"""
    try:
        print(f"\n{'='*60}\n正在处理文件: {file_path}")
        df = pd.read_csv(file_path)

        # 确定要绘制的列
        if args.all:
            numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
            columns_to_plot = [col for col in numeric_cols if col != args.xaxis]
        elif args.columns:
            columns_to_plot = args.columns
        else:
            columns_to_plot = [col for col in df.columns if col != args.xaxis]

        # 如果是文件夹模式，给图片加个前缀以免覆盖
        file_name_stem = os.path.splitext(os.path.basename(file_path))[0]

        plot_columns(df, columns_to_plot, args.xaxis, args.window, output_prefix=file_name_stem)

    except Exception as e:
        print(f"处理文件 {file_path} 时出错: {e}")

def main():
    parser = argparse.ArgumentParser(
        description='绘制CSV文件或文件夹内所有CSV的图表',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python plot_script.py data.csv                     # 处理单个文件
  python plot_script.py ./results/                  # 处理文件夹内所有CSV
  python plot_script.py ./data/ -a -w 50            # 批量处理并使用50个点平均
        """
    )

    parser.add_argument('path', help='CSV文件路径或文件夹路径')
    parser.add_argument('-c', '--columns', nargs='+', help='要绘制的列名列表')
    parser.add_argument('-x', '--xaxis', default='physical time', help='X轴列名')
    parser.add_argument('-a', '--all', action='store_true', help='绘制所有数值列')
    parser.add_argument('-w', '--window', type=int, default=None, help='平均窗口大小')

    args = parser.parse_args()

    if not os.path.exists(args.path):
        print(f"错误: 路径 '{args.path}' 不存在!")
        return

    # 判断是文件还是文件夹
    if os.path.isfile(args.path):
        process_single_file(args.path, args)
    elif os.path.isdir(args.path):
        csv_files = glob.glob(os.path.join(args.path, "*.csv"))
        if not csv_files:
            print(f"在文件夹中未找到CSV文件: {args.path}")
            return
        print(f"在文件夹中找到 {len(csv_files)} 个CSV文件，开始批量处理...")
        for csv_file in csv_files:
            process_single_file(csv_file, args)

    print(f"\n{'='*60}\n所有任务已完成!")

if __name__ == "__main__":
    main()
