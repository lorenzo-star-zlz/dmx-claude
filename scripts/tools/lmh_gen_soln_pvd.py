#!/usr/bin/python3

import os
import glob
import re
import argparse

def main(folders, output_filename):
    # 初始化文件列表
    dat_files_by_folder = []

    # 检查文件夹是否存在
    for folder in folders:
        if not os.path.isdir(folder):
            raise ValueError(f"Specified folder does not exist: {folder}")

        files = glob.glob(os.path.join(folder, '*.dmh.dat'))

        # 过滤掉除第一个文件夹以外的后续文件夹中的 "0-xxxxx.dmh.dat" 文件
        if folder != folders[0]:
            files = [f for f in files if not os.path.basename(f).startswith('0-')]

        # 按照文件名中的数字部分排序
        # 假设文件名格式为 "prefix-number-suffix.dmh.dat"
        def extract_number(file):
            match = re.search(r'(\d+)-(\d+\.\d+)', os.path.basename(file))
            if match:
                return int(match.group(1)), float(match.group(2))
            return float('inf'), float('inf')  # 如果无法解析，放到最后

        files.sort(key=extract_number)
        dat_files_by_folder.append(files)

    # 创建 .pvd 文件内容
    pvd_content = '<VTKFile type="Collection" version="0.1" byte_order="LittleEndian">\n'
    pvd_content += '  <Collection>\n'

    # 添加 DataSet 元素
    timestep = 0
    for files in dat_files_by_folder:
        for dat_file in files:
            relative_path = os.path.relpath(dat_file)  # 使用相对路径
            pvd_content += f'    <DataSet timestep="{timestep}" group="" part="0" file="{relative_path}"/>\n'
            timestep += 1

    pvd_content += '  </Collection>\n'
    pvd_content += '</VTKFile>'

    # 输出 .pvd 文件
    with open(output_filename, 'w') as f:
        f.write(pvd_content)

    print(f"PVD file '{output_filename}' created successfully!")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate a .pvd file from .dmh.dat files in specified folders.")
    parser.add_argument('-s', '--folders', metavar='F', type=str, nargs='+', required=True,
                        help='a list of folders to scan for .dmh.dat files')
    parser.add_argument('-o', '--output', type=str, default='allTimeSeries.pvd',
                        help='output .pvd file name (default: output.pvd)')
    args = parser.parse_args()
    main(args.folders, args.output)
