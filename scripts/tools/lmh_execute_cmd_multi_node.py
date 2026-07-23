#!/usr/bin/env python3
"""
在 node021-node068 节点上执行命令的脚本
"""

import argparse
import subprocess
import sys
import threading

def parse_node_range(node_str):
    """解析节点范围字符串，支持格式如: 21-31,34,35-43"""
    nodes = []

    # 按逗号分割不同范围
    for part in node_str.split(','):
        part = part.strip()
        if '-' in part:
            # 处理范围 21-31
            start, end = map(int, part.split('-'))
            nodes.extend(range(start, end + 1))
        else:
            # 处理单个节点
            nodes.append(int(part))

    # 去重并排序
    return sorted(set(nodes))

def execute_command_on_node(node_name, command):
    """在单个节点上执行命令并实时输出"""
    print(f"\n=== 在 {node_name} 上执行: {command} ===")

    try:
        # 创建子进程执行命令
        process = subprocess.Popen(
            ["ssh", node_name, command],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )

        # 实时读取输出
        def read_output(stream, prefix):
            for line in iter(stream.readline, ''):
                if line.strip():
                    print(f"{node_name} {prefix}: {line.strip()}")
            stream.close()

        # 创建线程来同时读取stdout和stderr
        stdout_thread = threading.Thread(
            target=read_output,
            args=(process.stdout, "OUT")
        )
        stderr_thread = threading.Thread(
            target=read_output,
            args=(process.stderr, "ERR")
        )

        stdout_thread.start()
        stderr_thread.start()

        # 等待进程完成
        process.wait()

        # 等待输出线程完成
        stdout_thread.join()
        stderr_thread.join()

        if process.returncode == 0:
            print(f"=== {node_name}: 执行成功 ===\n")
            return True
        else:
            print(f"=== {node_name}: 执行失败 (退出码: {process.returncode}) ===\n")
            return False

    except Exception as e:
        print(f"=== {node_name}: 执行异常 - {e} ===\n")
        return False

def main():
    parser = argparse.ArgumentParser(
        description='在 node021-node068 节点上执行命令',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=f'''
示例:
  # 在所有节点上执行 df -h
  {sys.argv[0]} -n 21-68 --cmd "df -h"

  # 在部分节点上执行复杂命令,
  {sys.argv[0]} -n 21-25,28,31 --cmd "du -sh /data2/* | sort -h"

  # 在单个节点上执行命令
  {sys.argv[0]} -n 25 --cmd "rm -rf /data2/lmh/solns_stg37_m1_4nodes"

注意事项:
  - 确保命令用引号包裹，特别是包含空格或特殊字符时
  - 节点范围必须在 21-68 之间
        '''
    )
    parser.add_argument('-n', '--nodes', required=True,
                       help='节点范围，支持格式: 21-31,34,35-43 或单个数字 25')
    parser.add_argument('--cmd', required=True,
                       help='要在节点上执行的命令,注意用引号包裹')

    args = parser.parse_args()

    # 解析节点范围
    try:
        nodes = parse_node_range(args.nodes)
    except ValueError as e:
        print(f"错误: 节点范围格式不正确 - {e}")
        sys.exit(1)

    # 验证节点在有效范围内 (21-68)
    invalid_nodes = [node for node in nodes if node < 21 or node > 68]
    if invalid_nodes:
        print(f"错误: 节点 {invalid_nodes} 不在有效范围 21-68 内")
        sys.exit(1)

    print(f"节点列表: {args.nodes}")
    print(f"执行命令: {args.cmd}")
    print(f"将在 {len(nodes)} 个节点上执行命令")
    print("=" * 60)

    # 执行命令
    success_count = 0
    failed_nodes = []

    for node_id in nodes:
        node_name = f"node{node_id:03d}"  # 格式化为 node021, node022 等

        if execute_command_on_node(node_name, args.cmd):
            success_count += 1
        else:
            failed_nodes.append(node_name)

    # 输出结果
    print("=" * 60)
    print(f"执行完成!")
    print(f"成功: {success_count}/{len(nodes)}")
    if failed_nodes:
        print(f"失败的节点: {' '.join(failed_nodes)}")

if __name__ == "__main__":
    main()
