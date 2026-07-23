import pandas as pd
import numpy as np
import argparse
import sys
import os

def remove_duplicate_points(data, distance_threshold=1e-8):
    """
    根据欧几里得距离去除重复的点

    参数:
    data: pandas DataFrame, 包含x, y, z三列数据
    distance_threshold: 距离阈值，小于此值的点视为重复点

    返回:
    去重后的DataFrame
    """
    if len(data) == 0:
        return data

    # 创建结果列表
    unique_points = []

    # 遍历所有点
    for i, point1 in data.iterrows():
        is_duplicate = False

        # 与已找到的唯一点比较
        for point2 in unique_points:
            # 计算欧几里得距离
            distance = np.sqrt(
                (point1['x'] - point2['x'])**2 +
                (point1['y'] - point2['y'])**2 +
                (point1['z'] - point2['z'])**2
            )

            # 如果距离小于阈值，则视为重复点
            if distance < distance_threshold:
                is_duplicate = True
                break

        # 如果不是重复点，则添加到唯一点列表中
        if not is_duplicate:
            unique_points.append(point1)

    # 将列表转换回DataFrame
    unique_data = pd.DataFrame(unique_points)

    return unique_data

def main():
    # 创建命令行参数解析器
    parser = argparse.ArgumentParser(description='处理CSV文件：按z坐标排序并去除重复点')
    parser.add_argument('input_file', help='输入CSV文件路径')
    parser.add_argument('-o', '--output_file', help='输出CSV文件路径，如未指定则自动生成')
    parser.add_argument('--distance_threshold', type=float, default=1e-6,
                       help='点之间的最小距离阈值（默认: 1e-8）')
    parser.add_argument('--x_col', default='Points:0', help='x坐标列名（默认: Points:0）')
    parser.add_argument('--y_col', default='Points:1', help='y坐标列名（默认: Points:1）')
    parser.add_argument('--z_col', default='Points:2', help='z坐标列名（默认: Points:2）')

    # 解析命令行参数
    args = parser.parse_args()

    # 如果没有指定输出文件，则自动生成
    if args.output_file is None:
        # 获取输入文件的基本名（不带路径）
        input_basename = os.path.basename(args.input_file)
        # 获取文件名（不带扩展名）
        filename_without_ext = os.path.splitext(input_basename)[0]
        # 生成输出文件名
        args.output_file = f"removeDupPoints_{filename_without_ext}.csv"
        print(f"未指定输出文件，将使用默认名称: {args.output_file}")

    try:
        # 读取CSV文件
        print(f"正在读取文件: {args.input_file}")
        df = pd.read_csv(args.input_file)

        # 检查所需的列是否存在
        required_cols = [args.x_col, args.y_col, args.z_col]
        missing_cols = [col for col in required_cols if col not in df.columns]
        if missing_cols:
            print(f"错误: CSV文件中缺少以下列: {missing_cols}")
            print(f"可用列: {list(df.columns)}")
            sys.exit(1)

        # 提取xyz坐标并重命名列
        df_xyz = df[[args.x_col, args.y_col, args.z_col]].copy()
        df_xyz.columns = ['x', 'y', 'z']

        print(f"原始数据点数: {len(df_xyz)}")

        # 按z坐标排序
        print(f"按z坐标排序...")
        df_sorted = df_xyz.sort_values('z').reset_index(drop=True)

        # 去除重复点
        print(f"去除距离小于{args.distance_threshold}的重复点...")
        df_unique = remove_duplicate_points(df_sorted, args.distance_threshold)

        # 恢复原始列名
        df_unique.columns = [args.x_col, args.y_col, args.z_col]

        # 保存结果
        df_unique.to_csv(args.output_file, index=False)
        print(f"去重后数据点数: {len(df_unique)}")
        print(f"结果已保存到: {args.output_file}")

        # 显示一些统计信息
        removed_count = len(df_sorted) - len(df_unique)
        print(f"已移除 {removed_count} 个重复点 ({removed_count/len(df_sorted)*100:.2f}%)")

    except FileNotFoundError:
        print(f"错误: 文件 '{args.input_file}' 不存在")
        sys.exit(1)
    except Exception as e:
        print(f"处理文件时发生错误: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
