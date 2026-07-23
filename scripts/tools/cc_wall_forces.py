#!/usr/bin/python3
#!/usr/bin/python3

import numpy as np
import matplotlib.pyplot as plt
import pandas as pd
import os
import re
import argparse
import json

# 按文件名中的数字排序
def extract_number(filename):
    match = re.search(r'^(\d+)-', filename)
    if match:
        return int(match.group(1))
    return float('inf')  # 如果没有识别码，将其放在最后


def wall_force(source_dir):
    # 配置文件相关设置
    config_filename = "wall_force_config.json"
    config_path = os.path.join(source_dir, config_filename)

    # 包含参数说明的默认配置
    default_config = {
        "parameter_descriptions": {
            "threshold_value": "控制从第n个数据点开始显示和计算（从0开始计数），设置为0表示使用全部数据。\n"
                               "如果不确定总数据量，建议先设为0运行一次，程序会显示数据总量供参考。",
            "data_average": "计算平均值时使用的最后n个数据点数量，0或负数表示使用全部数据计算平均值。",
            "reference_area": "参考面积，用于力系数的归一化计算",
            "ref_velocity": "参考速度，用于力系数的归一化计算",
            "ref_density": "参考密度，用于力系数的归一化计算",
            "ref_length": "参考长度，用于相关物理量的计算"
        },
        "threshold_value": 0,
        "data_average": 0,
        "reference_area": 2,
        "ref_velocity": 1,
        "ref_density": 1,
        "ref_length": 1
    }

    # 首次运行生成默认配置文件
    if not os.path.exists(config_path):
        with open(config_path, 'w', encoding='utf-8') as f:
            json.dump(default_config, f, indent=4, ensure_ascii=False)
        print(f"已在 {source_dir} 目录生成默认配置文件 {config_filename}")
        print("配置文件包含参数说明，请根据需要修改后重新运行")

    # 读取配置文件
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = json.load(f)
    except json.JSONDecodeError:
        print(f"错误：配置文件 {config_filename} 格式不正确，请检查JSON语法")
        return
    except Exception as e:
        print(f"读取配置文件失败：{str(e)}")
        return

    # 从配置文件获取参数（带默认值容错）
    threshold_value = config.get("threshold_value", default_config["threshold_value"])
    data_average = config.get("data_average", default_config["data_average"])
    reference_area = config.get("reference_area", default_config["reference_area"])
    ref_velocity = config.get("ref_velocity", default_config["ref_velocity"])
    ref_density = config.get("ref_density", default_config["ref_density"])
    ref_length = config.get("ref_length", default_config["ref_length"])


    # 获取所有 CSV 文件
    csv_files = [f for f in os.listdir(source_dir) if f.endswith('wall_forces.csv')]

    if not csv_files:
        print("错误：未在指定目录找到wall_forces.csv文件")
        return

    csv_files.sort(key=extract_number)


    # 初始化一个空的 DataFrame 用于合并数据
    merged_df = None
    allwall_force = None

    # 遍历每个 CSV 文件
    for file in csv_files:
        file_path = os.path.join(source_dir, file)
        # 读取 CSV 文件
        df = pd.read_csv(file_path)
        # 如果是第一个文件，直接赋值给 merged_df
        if merged_df is None:
            merged_df = df
            unique_bc_ids = merged_df['BC ID'].unique()
        else:
            # 合并数据，根据 BC ID 合并
            merged_df = pd.concat([merged_df, df], ignore_index=True)


    # 显示数据总量信息，帮助用户设置threshold_value
    total_data_points = len(merged_df)
    print(f"检测到总数据点数量：{total_data_points}")
    print(f"当前threshold_value设置为：{threshold_value}，将从第{threshold_value}个数据点开始处理")
    if threshold_value >= total_data_points:
        print(f"警告：threshold_value({threshold_value})大于等于总数据点数量({total_data_points})，将使用最后一个数据点")
        threshold_value = max(0, total_data_points - 1)


    Ref = 0.5 * ref_density * (ref_velocity **2) * reference_area
    merged_df_filtered = merged_df.iloc[threshold_value:]  # 过滤阈值后的数据

    # ========== 原有逻辑：单个BC ID处理 ==========
    for BC_ID in unique_bc_ids:
        filtered_df = merged_df_filtered[merged_df_filtered['BC ID'] == BC_ID]
        bc_data_points = len(filtered_df)
        print(f"\nBC ID {BC_ID} 有效数据点数量：{bc_data_points}")

        # 计算平均值（处理data_average为0的情况）
        if data_average <= 0:
            # 当data_average为0或负数时，使用全部数据
            avg_data = filtered_df
            print(f"BC ID {BC_ID}：使用全部{bc_data_points}个数据点计算平均值")
        else:
            # 确保不超过实际数据量
            actual_avg_count = min(data_average, bc_data_points)
            avg_data = filtered_df.tail(actual_avg_count)
            print(f"BC ID {BC_ID}：使用最后{actual_avg_count}个数据点计算平均值（配置值：{data_average}）")

        mean_cx = (avg_data['pres_x'] + avg_data['visc_x']).mean() / Ref
        mean_cy = (avg_data['pres_y'] + avg_data['visc_y']).mean() / Ref
        mean_cz = (avg_data['pres_z'] + avg_data['visc_z']).mean() / Ref

        # 绘制 X 方向的力
        plt.figure(figsize=(10, 6))
        plt.plot(filtered_df['physical time'], (filtered_df['pres_x'] + filtered_df['visc_x']) / Ref, marker='o', linestyle='-', color='b')
        plt.title(f'Wall Force_X for BC ID = {BC_ID}')
        plt.xlabel('physical time')
        plt.ylabel('Cx')
        plt.grid(True)
        # 添加平均值的水平线
        plt.axhline(y=mean_cx, color='r', linestyle='--', label=f'Mean Cx = {mean_cx:.4f}')
        plt.legend()
        plt.savefig(f'WallForceX_BCID={BC_ID}', dpi=300)
        plt.close()  # 关闭图形避免内存占用

        # 绘制 Y 方向的力
        plt.figure(figsize=(10, 6))
        plt.plot(filtered_df['physical time'], (filtered_df['pres_y'] + filtered_df['visc_y']) / Ref, marker='o', linestyle='-', color='b')
        plt.title(f'Wall Force_Y for BC ID = {BC_ID}')
        plt.xlabel('physical time')
        plt.ylabel('Cy')
        plt.grid(True)
        # 添加平均值的水平线
        plt.axhline(y=mean_cy, color='r', linestyle='--', label=f'Mean Cy = {mean_cy:.4f}')
        plt.legend()
        plt.savefig(f'WallForceY_BCID={BC_ID}', dpi=300)
        plt.close()  # 关闭图形避免内存占用

        # 绘制 Z 方向的力
        plt.figure(figsize=(10, 6))
        plt.plot(filtered_df['physical time'], (filtered_df['pres_z'] + filtered_df['visc_z']) / Ref, marker='o', linestyle='-', color='b')
        plt.title(f'Wall Force_Z for BC ID = {BC_ID}')
        plt.xlabel('physical time')
        plt.ylabel('Cz')
        plt.grid(True)
        # 添加平均值的水平线
        plt.axhline(y=mean_cz, color='r', linestyle='--', label=f'Mean Cz = {mean_cz:.4f}')
        plt.legend()
        plt.savefig(f'WallForceZ_BCID={BC_ID}', dpi=300)
        plt.close()  # 关闭图形避免内存占用

        output_csv_file = os.path.join(f'BC_ID_{BC_ID}.csv')
        filtered_df.to_csv(output_csv_file, index=False)
        print(f"已保存BC ID {BC_ID} 的数据到 {output_csv_file}")

    # ========== 新增逻辑：合并所有BC ID计算合力 ==========
    print("\n" + "="*50)
    print("开始处理所有BC ID的合力数据...")

    # 按物理时间分组，计算每个时间点所有BC ID的合力
    grouped_by_time = merged_df_filtered.groupby('physical time').agg({
        'pres_x': 'sum', 'visc_x': 'sum',
        'pres_y': 'sum', 'visc_y': 'sum',
        'pres_z': 'sum', 'visc_z': 'sum'
    }).reset_index()

    # 计算总数据点数量
    total_force_points = len(grouped_by_time)
    print(f"所有BC ID合并后有效数据点数量：{total_force_points}")

    # 计算合力平均值
    if data_average <= 0:
        avg_force_data = grouped_by_time
        print(f"合力计算：使用全部{total_force_points}个数据点计算平均值")
    else:
        actual_avg_count = min(data_average, total_force_points)
        avg_force_data = grouped_by_time.tail(actual_avg_count)
        print(f"合力计算：使用最后{actual_avg_count}个数据点计算平均值（配置值：{data_average}）")

    # 计算各方向合力的平均值（归一化后）
    mean_total_cx = (avg_force_data['pres_x'] + avg_force_data['visc_x']).mean() / Ref
    mean_total_cy = (avg_force_data['pres_y'] + avg_force_data['visc_y']).mean() / Ref
    mean_total_cz = (avg_force_data['pres_z'] + avg_force_data['visc_z']).mean() / Ref

    print(f"\n所有BC ID合力平均值（归一化后）：")
    print(f"Mean Total Cx = {mean_total_cx:.4f}")
    print(f"Mean Total Cy = {mean_total_cy:.4f}")
    print(f"Mean Total Cz = {mean_total_cz:.4f}")

    # 绘制合力-X方向
    plt.figure(figsize=(10, 6))
    plt.plot(grouped_by_time['physical time'], (grouped_by_time['pres_x'] + grouped_by_time['visc_x']) / Ref,
             marker='o', linestyle='-', color='darkblue')
    plt.title('Total Wall Force_X (All BC IDs Combined)')
    plt.xlabel('physical time')
    plt.ylabel('Total Cx')
    plt.grid(True)
    plt.axhline(y=mean_total_cx, color='r', linestyle='--', label=f'Mean Total Cx = {mean_total_cx:.4f}')
    plt.legend()
    plt.savefig('TotalWallForceX_All_BCIDs', dpi=300)
    plt.close()

    # 绘制合力-Y方向
    plt.figure(figsize=(10, 6))
    plt.plot(grouped_by_time['physical time'], (grouped_by_time['pres_y'] + grouped_by_time['visc_y']) / Ref,
             marker='o', linestyle='-', color='darkgreen')
    plt.title('Total Wall Force_Y (All BC IDs Combined)')
    plt.xlabel('physical time')
    plt.ylabel('Total Cy')
    plt.grid(True)
    plt.axhline(y=mean_total_cy, color='r', linestyle='--', label=f'Mean Total Cy = {mean_total_cy:.4f}')
    plt.legend()
    plt.savefig('TotalWallForceY_All_BCIDs', dpi=300)
    plt.close()

    # 绘制合力-Z方向
    plt.figure(figsize=(10, 6))
    plt.plot(grouped_by_time['physical time'], (grouped_by_time['pres_z'] + grouped_by_time['visc_z']) / Ref,
             marker='o', linestyle='-', color='darkred')
    plt.title('Total Wall Force_Z (All BC IDs Combined)')
    plt.xlabel('physical time')
    plt.ylabel('Total Cz')
    plt.grid(True)
    plt.axhline(y=mean_total_cz, color='r', linestyle='--', label=f'Mean Total Cz = {mean_total_cz:.4f}')
    plt.legend()
    plt.savefig('TotalWallForceZ_All_BCIDs', dpi=300)
    plt.close()

    # 保存合并后的合力数据到CSV
    total_force_csv = 'Total_Wall_Force_All_BCIDs.csv'
    grouped_by_time.to_csv(total_force_csv, index=False)
    print(f"\n已保存所有BC ID合并后的合力数据到 {total_force_csv}")

    # 保存合力平均值汇总
    avg_summary = pd.DataFrame({
        'Metric': ['Mean Total Cx', 'Mean Total Cy', 'Mean Total Cz'],
        'Value (Normalized)': [mean_total_cx, mean_total_cy, mean_total_cz]
    })
    avg_summary_csv = 'Total_Force_Average_Summary.csv'
    avg_summary.to_csv(avg_summary_csv, index=False)
    print(f"已保存合力平均值汇总到 {avg_summary_csv}")


def main():
    parser = argparse.ArgumentParser(description="计算指定目录内wall_force（含所有BC ID合力）")
    parser.add_argument("-s", "--source", required=True, help="源目录路径")

    args = parser.parse_args()

    # 检查源目录是否存在
    if not os.path.exists(args.source):
        print(f"错误: 源目录 '{args.source}' 不存在")
        return

    wall_force(args.source)
    print("\n操作完成！")

if __name__ == "__main__":
    main()






'''
import numpy as np
import matplotlib.pyplot as plt
import pandas as pd
import os
import re
import argparse
import json

# 按文件名中的数字排序
def extract_number(filename):
    match = re.search(r'^(\d+)-', filename)
    if match:
        return int(match.group(1))
    return float('inf')  # 如果没有识别码，将其放在最后


def wall_force(source_dir):
    # 配置文件相关设置
    config_filename = "wall_force_config.json"
    config_path = os.path.join(source_dir, config_filename)

    # 包含参数说明的默认配置
    default_config = {
        "parameter_descriptions": {
            "threshold_value": "控制从第n个数据点开始显示和计算（从0开始计数），设置为0表示使用全部数据。\n"
                               "如果不确定总数据量，建议先设为0运行一次，程序会显示数据总量供参考。",
            "data_average": "计算平均值时使用的最后n个数据点数量，0或负数表示使用全部数据计算平均值。",
            "reference_area": "参考面积，用于力系数的归一化计算",
            "ref_velocity": "参考速度，用于力系数的归一化计算",
            "ref_density": "参考密度，用于力系数的归一化计算",
            "ref_length": "参考长度，用于相关物理量的计算"
        },
        "threshold_value": 0,
        "data_average": 0,
        "reference_area": 2,
        "ref_velocity": 1,
        "ref_density": 1,
        "ref_length": 1
    }

    # 首次运行生成默认配置文件
    if not os.path.exists(config_path):
        with open(config_path, 'w', encoding='utf-8') as f:
            json.dump(default_config, f, indent=4, ensure_ascii=False)
        print(f"已在 {source_dir} 目录生成默认配置文件 {config_filename}")
        print("配置文件包含参数说明，请根据需要修改后重新运行")

    # 读取配置文件
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = json.load(f)
    except json.JSONDecodeError:
        print(f"错误：配置文件 {config_filename} 格式不正确，请检查JSON语法")
        return
    except Exception as e:
        print(f"读取配置文件失败：{str(e)}")
        return

    # 从配置文件获取参数（带默认值容错）
    threshold_value = config.get("threshold_value", default_config["threshold_value"])
    data_average = config.get("data_average", default_config["data_average"])
    reference_area = config.get("reference_area", default_config["reference_area"])
    ref_velocity = config.get("ref_velocity", default_config["ref_velocity"])
    ref_density = config.get("ref_density", default_config["ref_density"])
    ref_length = config.get("ref_length", default_config["ref_length"])


    # 获取所有 CSV 文件
    csv_files = [f for f in os.listdir(source_dir) if f.endswith('wall_forces.csv')]

    if not csv_files:
        print("错误：未在指定目录找到wall_forces.csv文件")
        return

    csv_files.sort(key=extract_number)


    # 初始化一个空的 DataFrame 用于合并数据
    merged_df = None
    allwall_force = None

    # 遍历每个 CSV 文件
    for file in csv_files:
        file_path = os.path.join(source_dir, file)
        # 读取 CSV 文件
        df = pd.read_csv(file_path)
        # 如果是第一个文件，直接赋值给 merged_df
        if merged_df is None:
            merged_df = df
            unique_bc_ids = merged_df['BC ID'].unique()
        else:
            # 合并数据，根据 BC ID 合并
            merged_df = pd.concat([merged_df, df], ignore_index=True)


    # 显示数据总量信息，帮助用户设置threshold_value
    total_data_points = len(merged_df)
    print(f"检测到总数据点数量：{total_data_points}")
    print(f"当前threshold_value设置为：{threshold_value}，将从第{threshold_value}个数据点开始处理")
    if threshold_value >= total_data_points:
        print(f"警告：threshold_value({threshold_value})大于等于总数据点数量({total_data_points})，将使用最后一个数据点")
        threshold_value = max(0, total_data_points - 1)


    Ref = 0.5 * ref_density * (ref_velocity **2) * reference_area
    merged_df = merged_df.iloc[threshold_value:]

    for BC_ID in unique_bc_ids:
        filtered_df = merged_df[merged_df['BC ID'] == BC_ID]
        bc_data_points = len(filtered_df)
        print(f"BC ID {BC_ID} 有效数据点数量：{bc_data_points}")

        # 计算平均值（处理data_average为0的情况）
        if data_average <= 0:
            # 当data_average为0或负数时，使用全部数据
            avg_data = filtered_df
            print(f"BC ID {BC_ID}：使用全部{bc_data_points}个数据点计算平均值")
        else:
            # 确保不超过实际数据量
            actual_avg_count = min(data_average, bc_data_points)
            avg_data = filtered_df.tail(actual_avg_count)
            print(f"BC ID {BC_ID}：使用最后{actual_avg_count}个数据点计算平均值（配置值：{data_average}）")

        mean_cx = (avg_data['pres_x'] + avg_data['visc_x']).mean() / Ref
        mean_cy = (avg_data['pres_y'] + avg_data['visc_y']).mean() / Ref
        mean_cz = (avg_data['pres_z'] + avg_data['visc_z']).mean() / Ref

        # 绘制 X 方向的力
        plt.figure(figsize=(10, 6))
        plt.plot(filtered_df['physical time'], (filtered_df['pres_x'] + filtered_df['visc_x']) / Ref, marker='o', linestyle='-', color='b')
        plt.title(f'Wall Force_X for BC ID = {BC_ID}')
        plt.xlabel('physical time')
        plt.ylabel('Cx')
        plt.grid(True)
        # 添加平均值的水平线
        plt.axhline(y=mean_cx, color='r', linestyle='--', label=f'Mean Cx = {mean_cx:.4f}')
        plt.legend()
        plt.savefig(f'WallForceX_BCID={BC_ID}', dpi=300)
        plt.close()  # 关闭图形避免内存占用

        # 绘制 Y 方向的力
        plt.figure(figsize=(10, 6))
        plt.plot(filtered_df['physical time'], (filtered_df['pres_y'] + filtered_df['visc_y']) / Ref, marker='o', linestyle='-', color='b')
        plt.title(f'Wall Force_Y for BC ID = {BC_ID}')
        plt.xlabel('physical time')
        plt.ylabel('Cy')
        plt.grid(True)
        # 添加平均值的水平线
        plt.axhline(y=mean_cy, color='r', linestyle='--', label=f'Mean Cy = {mean_cy:.4f}')
        plt.legend()
        plt.savefig(f'WallForceY_BCID={BC_ID}', dpi=300)
        plt.close()  # 关闭图形避免内存占用

        # 绘制 Z 方向的力
        plt.figure(figsize=(10, 6))
        plt.plot(filtered_df['physical time'], (filtered_df['pres_z'] + filtered_df['visc_z']) / Ref, marker='o', linestyle='-', color='b')
        plt.title(f'Wall Force_Z for BC ID = {BC_ID}')
        plt.xlabel('physical time')
        plt.ylabel('Cz')
        plt.grid(True)
        # 添加平均值的水平线
        plt.axhline(y=mean_cz, color='r', linestyle='--', label=f'Mean Cz = {mean_cz:.4f}')
        plt.legend()
        plt.savefig(f'WallForceZ_BCID={BC_ID}', dpi=300)
        plt.close()  # 关闭图形避免内存占用

        output_csv_file = os.path.join(f'BC_ID_{BC_ID}.csv')
        filtered_df.to_csv(output_csv_file, index=False)
        print(f"已保存BC ID {BC_ID} 的数据到 {output_csv_file}")


def main():
    parser = argparse.ArgumentParser(description="计算指定目录内wall_force")
    parser.add_argument("-s", "--source", required=True, help="源目录路径")

    args = parser.parse_args()

    # 检查源目录是否存在
    if not os.path.exists(args.source):
        print(f"错误: 源目录 '{args.source}' 不存在")
        return

    wall_force(args.source)
    print("操作完成！")

if __name__ == "__main__":
    main()
'''
