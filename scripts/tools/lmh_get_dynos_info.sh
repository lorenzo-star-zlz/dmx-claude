#!/bin/bash

# 检查参数
if [ $# -lt 1 ]; then
    echo "用法: $0 <日志文件> [排序选项]"
    echo "排序选项:"
    echo "  0 - 全部输出（默认）"
    echo "  1 - 按 bundle id 排序"
    echo "  2 - 按 dynos interface ID 排序"
    echo "  3 - 按显存大小排序"
    exit 1
fi

LOG_FILE="$1"
SORT_OPT="${2:-0}"  # 默认为0

# 检查文件是否存在
if [ ! -f "$LOG_FILE" ]; then
    echo "错误: 文件 '$LOG_FILE' 不存在"
    exit 1
fi

# 执行对应的排序功能
case "$SORT_OPT" in
    0)
        # 全部输出，不排序
        grep 'DYNOS int' "$LOG_FILE"
        ;;
    1)
        # 按bundle id排序

        echo -e "---------sort by bundle ID-------------------------\n"
        grep 'DYNOS int' "$LOG_FILE" | sort -t ' ' -k 2,2n
        ;;
    2)
        # 按dynos interface ID排序
        echo -e "---------sort by dynos interface ID-------------------------\n"
        grep 'DYNOS int' "$LOG_FILE" | awk -F'DYNOS interface ID: ' '{print ($2 ~ /^[0-9]/ ? $2 : "0") "" $0}' | sort -n
        ;;
    3)
        # 按显存大小排序
        echo -e "---------sort by dynos memory-------------------------\n"
        grep 'DYNOS int' "$LOG_FILE" | awk -F 'dynos_corr:' '{
            split($2, a, " MB");
            print a[1] " " $0
            }' | sort -n | sed 's/^[^ ]* //'

        ;;
    *)
        echo "错误: 无效的排序选项 '$SORT_OPT'"
        echo "请使用 0, 1, 2 或 3"
        exit 1
        ;;
esac
