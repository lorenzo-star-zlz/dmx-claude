#!/usr/bin/python3

import pandas as pd
import matplotlib.pyplot as plt
import argparse
import os
import numpy as np

def plot_columns(df, columns_to_plot, x_column='physical time', avg_window=None):
    """
    绘制指定列的图表

    参数:
    df: pandas DataFrame
    columns_to_plot: 要绘制的列名列表
    x_column: 作为x轴的列名，默认为'physical time'
    avg_window: 平均窗口大小，None表示所有数据，整数表示最后N个数据
    """

    # 确保x_column存在
    if x_column not in df.columns:
        print(f"错误: x轴列 '{x_column}' 不存在!")
        return

    # 计算要平均的数据范围
    if avg_window is not None and avg_window > 0:
        if avg_window <= len(df):
            avg_df = df.tail(avg_window)
            avg_info = f" (last {avg_window} data)"
        else:
            avg_df = df
            avg_info = f" (all {len(df)} data)"
    else:
        avg_df = df
        avg_info = f" (all {len(df)} data)"

    for col in columns_to_plot:
        if col not in df.columns:
            print(f"警告: 列 '{col}' 不存在，跳过...")
            continue

        if col == x_column:
            print(f"警告: 跳过x轴列 '{x_column}'，不绘制自身...")
            continue

        # 计算平均值
        if avg_window is not None and avg_window > 0:
            mean_value = df[col].tail(avg_window).mean()
        else:
            mean_value = df[col].mean()

        # 创建图表
        plt.figure(figsize=(12, 7))

        # 绘制所有数据
        plt.plot(df[x_column], df[col], marker='o', linestyle='-',
                linewidth=1.5, markersize=4, color='blue', alpha=0.7)

        # 如果指定了平均窗口，高亮显示用于平均的数据部分
        if avg_window is not None and avg_window > 0 and avg_window <= len(df):
            highlight_start = max(0, len(df) - avg_window)
            plt.axvspan(df[x_column].iloc[highlight_start], df[x_column].iloc[-1],
                       alpha=0.2, color='yellow', label=f'average aera')

        # 添加平均值水平线
        plt.axhline(y=mean_value, color='red', linestyle='--',
                   linewidth=2, alpha=0.8,
                   label=f'Mean{avg_info} = {mean_value:.6f}')
                   #label=f'Mean = {mean_value:.6f}')

        # 设置标题和标签
        title = f'{col} vs {x_column}'
        if avg_window:
            title += f' (last {avg_window} data average)'
        plt.title(title, fontsize=16, fontweight='bold')
        plt.xlabel(x_column, fontsize=12)
        plt.ylabel(col, fontsize=12)

        # 网格和样式
        plt.grid(True, alpha=0.3)
        plt.legend(fontsize=10, loc='best')

        # 自动调整布局
        plt.tight_layout()

        # 保存图表
        safe_filename = col.replace('/', '_').replace('\\', '_').replace(':', '_')
        filename = f'{safe_filename}'
        if avg_window:
            filename += f'_avg{avg_window}'
        filename += '.png'

        plt.savefig(filename, dpi=300, bbox_inches='tight')
        print(f"已保存图表: {filename}")

        # 关闭图形
        plt.close()

def main():
    # 设置命令行参数解析
    parser = argparse.ArgumentParser(
        description='绘制CSV文件中指定列的图表',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python plot_script.py data.csv                     # 绘制所有列
  python plot_script.py data.csv -c "列1" "列2"      # 绘制指定列
  python plot_script.py data.csv --all               # 绘制所有数值列
  python plot_script.py data.csv -a -w 50            # 绘制所有数值列，使用最后50个数据点平均
  python plot_script.py data.csv -c "列1" -x "时间" -w 100  # 指定X轴和平均窗口
        """
    )

    parser.add_argument('csv_file', help='CSV文件路径')
    parser.add_argument('-c', '--columns', nargs='+',
                       help='要绘制的列名列表（用空格分隔）')
    parser.add_argument('-x', '--xaxis', default='physical time',
                       help='X轴列名（默认为"physical time"）')
    parser.add_argument('-a', '--all', action='store_true',
                       help='绘制所有数值列（除了x轴列）')
    parser.add_argument('-w', '--window', type=int, default=None,
                       help='平均窗口大小，指定最后N个数据点进行平均（默认：所有数据）')

    args = parser.parse_args()

    # 检查文件是否存在
    if not os.path.exists(args.csv_file):
        print(f"错误: 文件 '{args.csv_file}' 不存在!")
        return

    try:
        # 读取CSV文件
        df = pd.read_csv(args.csv_file)
        print(f"成功读取文件: {args.csv_file}")
        print(f"数据形状: {df.shape}")
        print(f"数据行数: {len(df)}")
        print(f"可用列名: {list(df.columns)}\n")

        # 确定要绘制的列
        columns_to_plot = []

        if args.all:
            # 绘制所有数值列（除了x轴列）
            numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
            columns_to_plot = [col for col in numeric_cols if col != args.xaxis]
            print(f"将绘制所有数值列（{len(columns_to_plot)}列）:")
            for col in columns_to_plot:
                print(f"  - {col}")
        elif args.columns:
            # 绘制用户指定的列
            columns_to_plot = args.columns
            print(f"将绘制指定的列（{len(columns_to_plot)}列）:")
            for col in columns_to_plot:
                print(f"  - {col}")
        else:
            # 如果没有指定列，绘制除x轴外的所有列
            columns_to_plot = [col for col in df.columns if col != args.xaxis]
            print(f"将绘制所有列（除了{args.xaxis}，共{len(columns_to_plot)}列）:")
            for col in columns_to_plot:
                print(f"  - {col}")

        print("\n" + "="*50)

        # 打印平均窗口信息
        if args.window:
            print(f"\n平均窗口大小: {args.window} (最后{args.window}个数据点)")
            if args.window > len(df):
                print(f"警告: 指定的窗口大小({args.window})大于数据行数({len(df)})，将使用所有数据")
        else:
            print(f"\n平均窗口大小: 所有数据 ({len(df)}个数据点)")

        # 打印数据摘要
        print("\n数据摘要:")
        print(df.describe())

        print("\n" + "="*50)
        print("开始绘制图表...\n")

        # 绘制图表
        plot_columns(df, columns_to_plot, args.xaxis, args.window)

        # 打印平均值
        print("\n" + "="*50)
        print("各列平均值:")
        for col in columns_to_plot:
            if col in df.columns:
                if args.window and args.window > 0 and args.window <= len(df):
                    mean_val = df[col].tail(args.window).mean()
                    avg_info = f"最后{args.window}个点"
                else:
                    mean_val = df[col].mean()
                    avg_info = f"所有{len(df)}个点"
                print(f"{col}: {mean_val:.6f} [{avg_info}]")

        print(f"\n所有图表已保存为PNG格式!")

    except pd.errors.EmptyDataError:
        print(f"错误: 文件 '{args.csv_file}' 为空或格式不正确!")
    except Exception as e:
        print(f"处理文件时出错: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()
