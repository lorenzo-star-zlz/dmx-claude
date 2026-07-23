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
    config_filename = "turboRep.json"
    config_path = os.path.join(source_dir, config_filename)

    # 包含参数说明的默认配置
    default_config = {
        "parameter_descriptions": {
            "threshold_value": "控制从第n个数据点开始显示和计算（从0开始计数），设置为0表示使用全部数据。\n"
                               "如果不确定总数据量，建议先设为0运行一次，程序会显示数据总量供参考。",
            "data_average": "计算平均值时使用的最后n个数据点数量，0或负数表示使用全部数据计算平均值。",
            "turboRep_interval":"turboRep的时间输出间隔。"

        },
        "threshold_value": 0,
        "data_average": 0,
        "turboRep_interval": 1,
        "start_time": 0,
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
    turboRep_interval = config.get("turboRep_interval", default_config["turboRep_interval"])
    start_time = config.get("start_time", default_config["start_time"])

    # 获取所有 CSV 文件
    csv_files = [f for f in os.listdir(source_dir) if f.endswith('data.csv')]

    if not csv_files:
        print("错误：未在指定目录找到turboRep.csv文件")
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

    merged_df['physical time'] = (merged_df.reset_index(drop=True).index + 1)*turboRep_interval + start_time
    merged_df['Isentropic Efficiency'] = (merged_df['Total Pressure Ratio'] ** ((1.4 - 1) / 1.4) - 1) / (merged_df['Total Temperature Ratio'] - 1)
    filtered_df = merged_df.iloc[threshold_value:]



    filtered_df_points = len(filtered_df)
    print(f"有效数据点数量：{filtered_df_points}")

    # 计算平均值（处理data_average为0的情况）
    if data_average <= 0:
        # 当data_average为0或负数时，使用全部数据
        avg_data = filtered_df_points
        print(f"使用全部{filtered_df_points}个数据点计算平均值")
    else:
        # 确保不超过实际数据量
        actual_avg_count = min(data_average, total_data_points)
        avg_data = filtered_df.tail(actual_avg_count)
        print(f"使用最后{actual_avg_count}个数据点计算平均值（配置值：{data_average}）")


    #print(filtered_df)
    mean_Isentropic_Efficiency = filtered_df['Isentropic Efficiency'].mean()
    mean_Total_Pressure_Ratio = filtered_df['Total Pressure Ratio'].mean()
    mean_LPP_Mass_Flow = filtered_df['LPP Mass Flow'].mean()

    # 绘制特定数据
    plt.figure(figsize=(10, 6))
    plt.plot(filtered_df['physical time'], filtered_df['Isentropic Efficiency'], marker='o', linestyle='-', color='b')
    plt.title(f'Isentropic Efficiency')
    plt.xlabel('physical time')
    plt.ylabel('Isentropic Efficiency')
    plt.grid(True)
    # 添加平均值的水平线
    plt.axhline(y=mean_Isentropic_Efficiency, color='r', linestyle='--', label=f'Mean Isentropic Efficiency = {mean_Isentropic_Efficiency:.4f}')
    plt.legend()
    plt.savefig(f'Isentropic Efficiency', dpi=300)
    plt.close()  # 关闭图形避免内存占用

    plt.figure(figsize=(10, 6))
    plt.plot(filtered_df['physical time'], filtered_df['Total Pressure Ratio'], marker='o', linestyle='-', color='b')
    plt.title(f'Total Pressure Ratio')
    plt.xlabel('physical time')
    plt.ylabel('Total Pressure Ratio')
    plt.grid(True)
    # 添加平均值的水平线
    plt.axhline(y=mean_Total_Pressure_Ratio, color='r', linestyle='--', label=f'Mean Total Pressure Ratio = {mean_Total_Pressure_Ratio:.4f}')
    plt.legend()
    plt.savefig(f'Total Pressure Ratio', dpi=300)
    plt.close()  # 关闭图形避免内存占用

    plt.figure(figsize=(10, 6))
    plt.plot(filtered_df['physical time'], filtered_df['LPP Mass Flow'], marker='o', linestyle='-', color='b')
    plt.title(f'LPP Mass Flow')
    plt.xlabel('physical time')
    plt.ylabel('LPP Mass Flow')
    plt.grid(True)
    # 添加平均值的水平线
    plt.axhline(y=mean_LPP_Mass_Flow, color='r', linestyle='--', label=f'Mean LPP Mass Flow = {mean_LPP_Mass_Flow:.4f}')
    plt.legend()
    plt.savefig(f'LPP Mass Flow', dpi=300)
    plt.close()  # 关闭图形避免内存占用



    output_csv_file = os.path.join(f'TurboReport.csv')
    filtered_df.to_csv(output_csv_file, index=False)
    print(f"的数据已保存到 {output_csv_file}")


def main():
    parser = argparse.ArgumentParser(description="计算指定目录内turboRep")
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
