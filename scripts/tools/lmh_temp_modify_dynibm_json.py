#!/usr/bin/python3
import argparse
import os
import re
import json

def extract_base_and_time(filename):
    """从文件名中提取基名和时间项"""
    # 假设文件名格式为：base_time.dmt.h.abc.dmhd
    file_basename = os.path.basename(filename)
    base, time = file_basename, file_basenamefilename.split('-')[1]
    return base, float(time)

def main():
    parser = argparse.ArgumentParser(description='处理dmhdat文件并更新JSON配置')
    parser.add_argument('-j','--json_file', type=str, required=True,
                       help='路径到需要更新的JSON配置文件')
    parser.add_argument('-i','--init_file', type=str, required=True,
                       help='路径到dmhdat格式的初始文件')
    args = parser.parse_args()

    # 读取初始化文件名
    #init_filename = os.path.basename(args.init_file)
    #base_name, time_value = extract_base_and_time(init_filename)
    #print (time_value)

    file_basename = os.path.basename(args.init_file)
    match = re.search(r'-(\d+\.\d+)', file_basename)
    if match:
        time_str = match.group(1)
        try:
            time_value = float(time_str)
        except ValueError:
            print("无法将提取的字符串转换为浮点数")
    else:
        print("未找到时间值")

    try:
        # 打开并读取JSON配置文件
        with open(args.json_file, 'r') as file:
            json_config = json.load(file)

        # 更新base和time值到相应的字段
        json_config['soln_init_info']['soln_file_name'] = args.init_file
        json_config['soln_init_info']['init_from_file'] = True
        json_config['control']['start_time'] = 0.0

        #cur_case_name=json_config['control']['case_name']


        # 获取第一个MMR规则的effective_time_period的第一个元素
        mmr_rules = json_config.get('dynamic_ibm_info', {}).get('solid_mesh_move_rule', [])
        if mmr_rules:
            first_mmr = mmr_rules[0]
            effective_time_period = first_mmr.get('effective_time_period', [])
            if len(effective_time_period) > 0:
                # 更新第一个有效时间值为提取的时间
                original_value = effective_time_period[0]
                print(f"Original effective time period value: {original_value}")
                #effective_time_period[0] = original_value - time_value
                effective_time_period[0] = - time_value
                print(f"Updated effective time period value: {effective_time_period[0]}")

                json_config['control']['start_time'] = time_value
                print(f"Updated start time value: {-effective_time_period[0]}")

        # 将更新后的配置写回文件
        #with open(args.json_file, 'w') as file:
        #    json.dump(json_config, file, indent=4)

        # Generate output filename
        filename_without_ext = args.json_file.rsplit('.', 1)[0]
        output_filename = f"{filename_without_ext}-updated.json"

        # Write the modified JSON to a new file
        with open(output_filename, 'w') as f:
            json.dump(json_config, f, indent=4)  # Keep original indentation

        print(f"Updated JSON saved to {output_filename}")

    except FileNotFoundError:
        print(f"Error: JSON file '{args.json_file}' not found.")
    except json.JSONDecodeError:
        print(f"Error: Failed to decode JSON from file '{args.json_file}'.")
    except KeyError as e:
        print(f"Error: Missing key in JSON configuration: {e}")
    except Exception as e:
        print(f"An unexpected error occurred: {e}")

if __name__ == "__main__":
    main()
