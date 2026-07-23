#!/bin/bash

#************************ Help ****************************
_display_usage(){
    echo -e "Usage: $0 solnDir \n"
    echo -e "E.g:\n $0 solns "
    }

if [[ $# -eq 0 || ( $@ == "--help" ) || $@ == "-h" ]]; then
    _display_usage
    exit 0
fi

# 指定文件夹路径
folder_path=$1

# 获取文件列表并按生成时间排序
# files=($(ls -t "$folder_path"))
files=($(ls -t "$folder_path"/*.dmh.dat ))
#files=($(ls -t "$folder_path" ))

# 初始化变量
total_interval=0
count=0

# 循环遍历文件列表并计算间隔
for ((i=0; i<${#files[@]}-1; i++))
do
  current_file="${files[i]}"
  next_file="${files[i+1]}"

  # 检查文件名是否以 .dmh.dat 结尾
  if [[ $current_file == *.dmh.dat && $next_file == *.dmh.dat ]]; then
    # 获取文件的生成时间（epoch时间戳）
    #current_time=$(stat -c %Y "$folder_path/$current_file")
    #next_time=$(stat -c %Y "$folder_path/$next_file")
    current_time=$(stat -c %Y "$current_file")
    next_time=$(stat -c %Y "$next_file")

    # 使用 awk 计算时间间隔（小时）
    time_interval=$(awk -v start="$current_time" -v end="$next_time" 'BEGIN{ printf "%.2f", (start - end) / 3600 }')

    # 更新总时间和计数器
    total_interval=$(awk -v total="$total_interval" -v interval="$time_interval" 'BEGIN{ printf "%.2f", total + interval }')
    count=$((count + 1))

    # 输出当前文件和下一个文件的间隔
    echo " $current_file - $next_file, time interval: $time_interval 小时"
  fi
done

# 计算平均时间间隔
average_interval=$(awk -v total="$total_interval" -v count="$count" 'BEGIN{ printf "%.2f", total / count }')

# 获取最新文件和第一个文件的生成时间
first_file="${files[0]}"
last_file="${files[-1]}"
first_time=$(stat -c %Y "$first_file")
last_time=$(stat -c %Y "$last_file")

# 使用 awk 计算总时间间隔（小时）
total_time=$(awk -v start="$first_time" -v end="$last_time" 'BEGIN{ printf "%.2f", (start - end) / 3600 }')

# 输出平均时间和总时间
echo "平均时间间隔为：$average_interval 小时"
echo "总时间为：$total_time 小时 ($first_file)"
