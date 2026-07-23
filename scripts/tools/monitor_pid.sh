#!/bin/bash

# ===================== 配置 =====================
INTERVAL=120      # 检查间隔：120秒 = 2分钟
# =================================================

# 参数检查
if [ $# -ne 2 ]; then
    echo "用法：$0 <PID> <日志文件>"
    echo "示例：$0 12345 monitor.log"
    exit 1
fi

PID="$1"
LOG_FILE="$2"

# 检查PID是否有效
if ! ps -p "$PID" >/dev/null 2>&1; then
    echo "错误：PID $PID 不存在"
    exit 1
fi

# 输出表头
header="================================================
监控 PID: $PID   检查间隔: 2分钟   日志: $LOG_FILE
时间                运行时间      RES(GB)  CPU(%)
================================================="

echo "$header"
echo "$header" >> "$LOG_FILE"

# 循环监控
while true; do
    # 获取进程信息
    stats=$(ps -p "$PID" -o etime=,rss=,pcpu= --no-headers 2>/dev/null)

    if [ -z "$stats" ]; then
        msg="[$(date '+%Y-%m-%d %H:%M:%S')] 进程已退出"
        echo "$msg"
        echo "$msg" >> "$LOG_FILE"
        exit 0
    fi

    etime=$(echo "$stats" | awk '{print $1}')
    rss_kb=$(echo "$stats" | awk '{print $2}')
    cpu=$(echo "$stats" | awk '{print $3}')

    # 转 GB
    rss_g=$(echo "scale=2; $rss_kb / 1024 / 1024" | bc)
    now=$(date '+%Y-%m-%d %H:%M:%S')

    # 格式化输出
    line=$(printf "%-19s  %-12s  %6.2f    %6.1f" "$now" "$etime" "$rss_g" "$cpu")

    echo "$line"
    echo "$line" >> "$LOG_FILE"

    sleep "$INTERVAL"
done
