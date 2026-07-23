#!/usr/bin/python3
import re
import argparse
import json
from datetime import datetime



def parse_log_times(file_path):
    """解析日志文件，分别返回物理时间和wall time列表"""
    physical_times = []
    wall_times = []

    with open(file_path, 'r') as file:
        for line in file:
            if "simulation time reached with monitor" in line:
                # 提取物理时间
                parts = line.split()
                if len(parts) >= 2:
                    physical_time_str = parts[1].rstrip(':')

                    # 提取wall time
                    if '[Wall time:' in line:
                        wall_time_str = line.split('[Wall time: ')[1].split(']')[0]

                        try:
                            physical_times.append(float(physical_time_str))
                            wall_times.append(float(wall_time_str))
                        except ValueError:
                            print(f"警告: 无法解析行: {line}")

    return physical_times, wall_times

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


def calculate_total_solution_points(mesh_cell_count, solver_signature):
    """根据网格数和求解器签名中的 k 阶数计算三维总解点数。"""
    mesh_match = re.search(r'\d[\d,]*', str(mesh_cell_count))
    if not mesh_match:
        return None

    signatures = solver_signature if isinstance(solver_signature, (list, tuple)) else [solver_signature]
    for signature in signatures:
        order_match = re.search(r'(?:^|\.)k(\d+)(?:\.|$)', str(signature))
        if order_match:
            mesh_cells = int(mesh_match.group().replace(',', ''))
            points_per_direction = int(order_match.group(1)) + 1
            return mesh_cells * points_per_direction ** 3

    return None




def extract_config_to_json(file_path, output_json_name="extracted_fromLog.json"):
    """
    从日志文件提取config内容，补全顶层JSON括号，并用json模块写入指定文件
    """
    with open(file_path, 'r', encoding='utf-8') as file:
        log_data = file.read()

    # 正则匹配config内容
    pattern = re.compile(
        r'"config": \{[\s\S]*?(?=\s*Parsed JSON input is repeated as above)',
        re.DOTALL
    )
    match = pattern.search(log_data)
    if not match:
        print("未找到目标config内容")
        return None

    # 补全顶层JSON结构
    config_content_str = match.group()

    '''
    # ===================== 终极方案：逐行删除 MPI 垃圾行 =====================
    lines = config_content_str.split('\n')  # 按行切开
    new_lines = []
    for line in lines:
        # 只要这一行包含 MPI 垃圾关键字，直接跳过（整行删除）
        if "This is the MPI rank" in line:
            continue  # 直接删掉！不加入新内容
        new_lines.append(line)

    clean_content = '\n'.join(new_lines)  # 重新拼回去
    # ======================================================================





   # ===================== 【关键】正确正则：匹配前面空白 + MPI整段 =====================
    mpi_pattern = re.compile(r'\s*This is the MPI rank[\s\S]*?\]', re.DOTALL)

    # ===================== 【调试】打印所有匹配到的内容 =====================
    print("\n" + "="*60)
    print("🔍 正则匹配到的 所有 MPI 垃圾内容 如下：")
    print("="*60)
    all_matches = mpi_pattern.findall(config_content_str)
    for i, m in enumerate(all_matches):
        print(f"\n--- 匹配项 {i+1} ---")
        print(repr(m))  # repr 会显示空格、换行、tab，绝不隐藏！
    print("="*60 + "\n")

    # 执行替换
    clean_content = mpi_pattern.sub('', config_content_str)

    # =========================================================================
    '''
    # ===================== 【真正完美】暴力清除 MPI 垃圾 =====================
    # 1. 删掉所有 MPI 垃圾整段（含前后空白换行）
    config_content_str = re.sub(r'\s*This is the MPI rank[\s\S]*?\]', '', config_content_str)

    # 2. 修复断行：把 "key"\n: 变成 "key": （解决你现在的报错）
    config_content_str = re.sub(r'"\s*\n\s*:', '":', config_content_str)

    # ========================================================================


    # ===================== 【核心修复】把被切断的单词粘回去 =====================
    # 修复：abc\ndef → abcdef （字母 + 换行 + 字母）
    config_content_str = re.sub(r'([a-zA-Z0-9_])\n([a-zA-Z0-9_])', r'\1\2', config_content_str)


    full_json_str = '{' + config_content_str

    '''
    txt_output = "full_json_str.txt"
    with open(txt_output, 'w', encoding='utf-8') as f:
            f.write(full_json_str)
    print(f"已将 full_json_str 写入：{txt_output}")
    '''
    try:
        full_json_dict = json.loads(full_json_str)
    except json.JSONDecodeError as e:
        print(f"提取的内容无法解析为JSON：{e}")
        return None

    # 写入JSON文件
    with open(output_json_name, 'w', encoding='utf-8') as f:
        json.dump(full_json_dict, f, ensure_ascii=False, indent=4)

    print(f"JSON文件已生成：{output_json_name}")
    return output_json_name

def extract_rotational_rpms(json_data):
    """
    只抽取is_rotational为true的规则中的angular_speed_in_rpm值
    返回去重后的列表，如果值不一致则报错
    """
    try:
        if isinstance(json_data, str):
            data = json.loads(json_data)
        else:
            data = json_data

        # 提取所有is_rotational为true的角速度
        rpms = []
        rules = data.get('mesh_move_rules', {}).get('uniform_speed_rigid_body_move', [])

        for rule in rules:
            if rule.get('is_rotational') == True:
                rpm = rule.get('angular_speed_in_rpm')
                if rpm is not None:
                    rpms.append(rpm)

        if not rpms:
            print("未找到旋转区域的RPM值")
            return []

        # 检查是否所有值相同
        unique_rpms = list(set(rpms))

        if len(unique_rpms) == 1:
            print(f"✓ 所有旋转区域RPM值相同: {unique_rpms[0]}")
            return unique_rpms
        else:
            print(f"✗ 错误: 旋转区域的RPM值不一致! 发现的值: {unique_rpms}")
            return unique_rpms

    except Exception as e:
        print(f"提取RPM时出错: {e}")
        return []

def get_json_value_by_key(json_data, key_path):
    """
    根据key路径获取JSON中的值
    支持点分隔的路径，如 "mesh_move_rules.uniform_speed_rigid_body_move"
    """
    try:
        if isinstance(json_data, str):
            data = json.loads(json_data)
        else:
            data = json_data

        # 分割key路径
        keys = key_path.split('.')
        current = data

        # 逐级访问
        for key in keys:
            if isinstance(current, dict) and key in current:
                current = current[key]
            else:
                return None
        #print (current)
        return current

    except Exception as e:
        print(f"获取JSON值时出错: {e}")
        return None

def main():
    parser = argparse.ArgumentParser(description='从日志文件提取配置并分析旋转RPM')
    parser.add_argument('-l', '--log', dest='log_file', required=True, help='输入日志文件路径')
    parser.add_argument('-j', '--json', dest='json_file', required=False, default='extracted_fromLog.json',
                       help='输出JSON文件路径')
    parser.add_argument('-r', '--rpm', dest='analyze_rpm', action='store_true',
                       help='提取并分析旋转RPM值')
    parser.add_argument('-k', '--key', dest='key_path', required=False,
                       help='从JSON中获取指定key的值，使用点分隔路径，如: mesh_move_rules.uniform_speed_rigid_body_move')

    args = parser.parse_args()

    # 抽取时刻
    physical_times, wall_times = parse_log_times(args.log_file)
    time_intervals = calculate_intervals(wall_times)
    average_interval = sum(time_intervals) / len(time_intervals)


    # 从日志文件提取JSON配置
    json_file_path = extract_config_to_json(args.log_file, args.json_file)

    if not json_file_path:
        return

    # 加载提取的JSON数据
    with open(json_file_path, 'r', encoding='utf-8') as f:
        extracted_data = json.load(f)

    # 从json获取数据
    monitor_time = get_json_value_by_key(extracted_data, 'control.monitor_time_interval')

    # 如果指定了-k参数，获取指定key的值
    if args.key_path:
        print(f"\n查询Key: {args.key_path}")
        value = get_json_value_by_key(extracted_data, args.key_path)
        print(f"结果: {value}")

    print("\n" + "-" * 60)
    print ("dmxsol deploy ID:", extract_deploy_id(args.log_file))
    solver_signature = get_json_value_by_key(extracted_data, 'control.solver_signature')
    mesh_total_cell_counts = extract_mesh_info(args.log_file)
    print ("solver signature:", solver_signature)
    #print ("GPU Device ID:", extract_gpu_device(args.log_file))
    print ("Mesh total cell counts:", mesh_total_cell_counts)
    total_solution_points = calculate_total_solution_points(mesh_total_cell_counts, solver_signature)
    if total_solution_points is not None:
        print(f"Total Solution Points: {total_solution_points} ({total_solution_points / 1e8:.1f} 亿)")
    else:
        print("Total Solution Points: 无法从 mesh count 或 solver signature 中解析")

    if get_json_value_by_key(extracted_data, 'control.use_mpirun'):
        print (f'MPI Mode : True')
        mpi_hosts = get_json_value_by_key(extracted_data, 'control.mpirun_host_name_list')
        print (f'MPI hosts are : {mpi_hosts}')
    gpus_lists = get_json_value_by_key(extracted_data, 'control.hardware_device_id_list')
    total_gpus_num =sum(len(gpu_list) for gpu_list in gpus_lists)
    print (f'Totol number of gpus is {total_gpus_num}')
    #print("Monitor time:", monitor_time)
    print(f'total monitor samples {len(time_intervals)}; Mean Wall Time: {average_interval} / {monitor_time} 秒')

    # 如果指定了-r参数，分析旋转RPM
    if args.analyze_rpm:
        print("\n" + "=" * 60)
        print("旋转RPM分析")

        rpms = extract_rotational_rpms(extracted_data)
        print(f"最终RPM值: {rpms}")

        physical_time_per_degree = 60 / (abs(rpms[0]) * 360)
        wall_time_per_degree = physical_time_per_degree / monitor_time * average_interval
        wall_time_perrpm = 1/abs(rpms[0])*60/monitor_time*average_interval/3600
        print(f'Latest time is {physical_times[-1]} , Rotates {rpms[0]/60*360*physical_times[-1]:.2f} degree ; {rpms[0]/60*360*physical_times[-1]/360:.2f} Revolution')
        print(f"Physical Time for Rotating 1 Degree: {physical_time_per_degree:.6g} 秒")
        print(f"Wall Time for Rotating 1 Degree: {wall_time_per_degree:.2f} 秒，{wall_time_per_degree/60:.2f} 分钟，{wall_time_per_degree/3600:.2f} 小时")
        print(f"Wall Time for 1 RPM  : {wall_time_perrpm:.2f} 小时，{wall_time_perrpm/24:.2f} 天")
        #print("=" * 60 + "\n")


    start_time = get_json_value_by_key(extracted_data, 'control.start_time')
    end_time =  get_json_value_by_key(extracted_data, 'control.end_time')
    # 计算总模拟时间（秒）
    total_sim_seconds = (end_time - start_time) /  float(monitor_time) * float(average_interval)
    left_over_time = (total_sim_seconds - wall_times[-1]) / 3600
    print("\n" + "*" * 60)
    print(f'Sim starts time: {start_time} 秒, and end time: {end_time} 秒')
    print(f'Sim now reached physical time {physical_times[-1]} 秒')
    print(f'Total Wall Time Spent: {wall_times[-1]/3600:.2f} 小时，{wall_times[-1]/3600/24:.2f} 天')
    print(f'Estimated Left Over Wall Time: {left_over_time:.2f} 小时，{left_over_time/24:.2f} 天')




if __name__ == "__main__":
    main()
