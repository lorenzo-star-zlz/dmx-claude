#!/bin/bash

# 提示用户输入进程ID
# echo "请输入进程ID："
# read pid
pid=$1

# 使用ps命令获取进程的虚拟内存和物理内存使用情况（以KB为单位）
memory_info=$(ps -p $pid -o vsz=,rss=)

# 检查是否成功获取到内存使用情况
if [[ -n $memory_info ]]; then
    # 使用awk进行运算和格式化输出
    #virtual_memory=$(echo "$memory_info" | awk '{printf "%.2f", $1/1024/1024}')
    physical_memory=$(echo "$memory_info" | awk '{printf "%.2f", $2/1024/1024}')

    # echo "进程 $pid 的虚拟内存使用情况为：$virtual_memory GB"
    echo "进程 $pid 的物理内存使用情况为：$physical_memory GB"
else
    echo "无法获取进程 $pid 的内存使用情况"
fi
