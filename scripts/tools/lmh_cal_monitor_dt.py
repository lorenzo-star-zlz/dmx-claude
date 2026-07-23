#!/usr/bin/python3

from datetime import datetime
import argparse
import re

def parse_log(file_path):
    timestamps = []
    with open(file_path, 'r') as file:
        for line in file:
            #if "simulation time reached with b2digest" in line or "simulation time reached with monitor" in line:
            #if "simulation time reached with b2digest" in line:
            if "simulation time reached with monitor" in line:
                timestamp_str = line.split('[Wall time: ')[1].split(']')[0]
                #print(line)
                #print (timestamp_str)
                #timestamp = datetime.strptime(timestamp_str, "%H:%M:%S.%f")
                timestamps.append(float(timestamp_str))
            else:
                pass
    return timestamps

def calculate_intervals(timestamps):
    time_intervals = []
    for i in range(1, len(timestamps)):
        interval = timestamps[i] - timestamps[i-1]
        time_intervals.append(interval)

    print (timestamps[-10:-1])
    return time_intervals

def extract_deploy_id(file_path):
    with open(file_path, 'r') as file:
        log_data = file.read()
    # Regular expression to find deploy ID
    deploy_id_pattern = re.compile(r'deploy ID:\s*(\d+)',re.IGNORECASE)

    # Extracting the deploy ID
    deploy_id_match = deploy_id_pattern.search(log_data)
    deploy_id = deploy_id_match.group(1) if deploy_id_match else None

    return deploy_id

def extract_gpu_device(file_path):
    with open(file_path, 'r') as file:
        log_data = file.read()
    # Regular expression to find deploy ID
    gpu_device_pattern = re.compile(r'Using hardware device\(s\) (.*?)\n')

    # Extracting the deploy ID
    gpu_device_match = gpu_device_pattern.search(log_data)
    # print (gpu_device_match)
    gpu_device = gpu_device_match.group(1) if gpu_device_match else None

    return gpu_device

def extract_solver_name(file_path):
    with open(file_path, 'r') as file:
        log_data = file.read()
    # 正则表达式匹配Solver名称
    solver_pattern = re.compile(r'Solver (.*?) is selected\.')

    # 提取Solver名称
    solver_match = solver_pattern.search(log_data)
    solver_name = solver_match.group(1) if solver_match else None

    return solver_name


def extract_mesh_info(file_path):
    with open(file_path, 'r') as file:
        log_data = file.read()
    # Regular expression to find deploy ID
    gpu_device_pattern = re.compile(r'Mesh total cell counts:(.*?)\n')

    # Extracting the deploy ID
    gpu_device_match = gpu_device_pattern.search(log_data)
    # print (gpu_device_match)
    gpu_device = gpu_device_match.group(1) if gpu_device_match else None

    return gpu_device

def extract_monitor_time_interval_from_file(file_path):
    with open(file_path, 'r') as file:
        log_data = file.read()

    # Regular expression to find monitor_time_interval
    monitor_time_interval_pattern = re.compile(r'"monitor_time_interval":\s*([\d.eE+-]+)')

    # Extracting the monitor_time_interval
    monitor_time_interval_match = monitor_time_interval_pattern.search(log_data)
    monitor_time_interval = monitor_time_interval_match.group(1) if monitor_time_interval_match else None

    #print (monitor_time_interval)
    return monitor_time_interval

def extract_start_end_time_from_file(file_path):
    with open(file_path, 'r') as file:
        log_data = file.read()

    start_time_pattern = re.compile(r'"start_time":\s*([\d.eE+-]+)')
    end_time_pattern = re.compile(r'"end_time":\s*([\d.eE+-]+)')

    start_time_match = start_time_pattern.search(log_data)
    end_time_match = end_time_pattern.search(log_data)

    # 转换为浮点数
    start_time = float(start_time_match.group(1)) if start_time_match else None
    end_time = float(end_time_match.group(1)) if end_time_match else None

    return start_time, end_time

def main():
    parser = argparse.ArgumentParser(description='Parse log file and calculate time intervals.')
    parser.add_argument('-l', '--log', dest='log_file', required=True, help='Path to the log file')
    args = parser.parse_args()

    timestamps = parse_log(args.log_file)

    time_intervals = calculate_intervals(timestamps)
    monitor_time = extract_monitor_time_interval_from_file(args.log_file)
    average_interval = sum(time_intervals) / len(time_intervals)

    print ("deploy ID:", extract_deploy_id(args.log_file))
    print ("solver signature:", extract_solver_name(args.log_file))
    print ("GPU Device ID:", extract_gpu_device(args.log_file))
    print ("Mesh total cell counts:", extract_mesh_info(args.log_file))
    #print (extract_monitor_time_interval_from_file(args.log_file))
    print("Monitor time:", monitor_time)
    print("total monitor samples", len(time_intervals),"; Mean Wall Time:", average_interval, "秒")

    start_time, end_time = extract_start_end_time_from_file(args.log_file)
    if start_time is None or end_time is None:
        print("无法提取开始时间或结束时间")
        return None, None

    # 计算总模拟时间（秒）
    total_sim_seconds = (end_time - start_time) /  float(monitor_time) * float(average_interval)

    # 转换为小时
    total_sim_hours = total_sim_seconds / 3600

    # 转换为天
    total_sim_days = total_sim_hours / 24

    # cal left over time
    left_over_time = (total_sim_seconds - timestamps[-1]) / 3600

    print(f'Sim starts time: {start_time} 秒, and end time: {end_time} 秒')
    print(f'Estimated Total Sim Wall Time: {total_sim_hours:.2f} 小时, {total_sim_days:.2f} 天')
    print(f'Total Wall Time Spent: {timestamps[-1]/3600:.2f} 小时，{timestamps[-1]/3600/24:.2f} 天')
    print(f'Estimated Left Over Wall Time: {left_over_time:.2f} 小时，{left_over_time/24:.2f} 天')

if __name__ == "__main__":
    main()
