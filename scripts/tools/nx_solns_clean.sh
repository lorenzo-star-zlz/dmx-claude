#!/bin/bash
# 脚本：solns_clean.sh
# 保留最近的 .dmh.dat 文件，删除其他文件

# 显示帮助信息
show_help() {
    echo "用法: $0 [选项] 要保留的文件数量"
    echo ""
    echo "选项:"
    echo "  -h, --help     显示此帮助信息"
    echo "  -d, --dry-run  只显示要保留/删除的文件，不实际删除"
    echo "  -n, --numeric  按文件名中的数字排序保留（默认按修改时间排序）"
    echo "  -s, --source   指定源文件夹路径（默认为当前目录）"
    echo ""
    echo "参数:"
    echo "  要保留的文件数量 要保留的最新文件数量"
    echo ""
    echo "注意: 此脚本会保留最新的N个文件，删除其他所有文件！"
    echo ""
    echo "示例:"
    echo "  $0 10                    # 保留当前目录下最近的10个.dmh.dat文件，删除其他"
    echo "  $0 -s solns/ 5          # 保留solns目录下最近的5个.dmh.dat文件，删除其他"
    echo "  $0 -s solns/ -n 5       # 按数字排序保留最近的5个.dmh.dat文件，删除其他"
    echo "  $0 -s solns/ -d 15      # 显示要保留的15个文件，不实际删除（如您图中所示）"
    echo "  $0 --source solns/ --dry-run 15  # 同上，长选项格式"
    exit 0
}

# 默认参数
KEEP_COUNT=""
DIR="."
DRY_RUN=0
SORT_BY_TIME=1  # 1=按时间排序，0=按数字排序
SET_DIR=0       # 标记是否已设置目录

# 解析命令行参数
while [[ $# -gt 0 ]]; do
    case $1 in
        -h|--help)
            show_help
            ;;
        -d|--dry-run)
            DRY_RUN=1
            shift
            ;;
        -n|--numeric)
            SORT_BY_TIME=0
            shift
            ;;
        -s|--source)
            if [[ -z "$2" ]]; then
                echo "错误: -s 选项需要一个文件夹路径参数"
                exit 1
            fi
            DIR="$2"
            SET_DIR=1
            shift 2
            ;;
        -*)
            echo "错误: 未知选项 $1"
            echo "使用 $0 -h 查看帮助"
            exit 1
            ;;
        *)
            if [[ $1 =~ ^[0-9]+$ ]]; then
                KEEP_COUNT=$1
            else
                echo "错误: 参数 '$1' 不是有效的数字"
                echo "使用 $0 -h 查看帮助"
                exit 1
            fi
            shift
            ;;
    esac
done

# 检查必需参数
if [[ -z "$KEEP_COUNT" ]]; then
    echo "错误: 需要指定要保留的文件数量"
    echo "使用 $0 -h 查看帮助"
    exit 1
fi

# 检查目录是否存在
if [[ ! -d "$DIR" ]]; then
    echo "错误: 目录 '$DIR' 不存在"
    exit 1
fi

# 检查目录是否以斜杠结尾（如果不是，添加斜杠）
if [[ "$DIR" != */ ]] && [[ "$DIR" != "." ]]; then
    DIR="$DIR/"
fi

# 检查目录中是否有 .dmh.dat 文件
echo "正在扫描目录: $DIR"
FILE_COUNT=$(find "$DIR" -maxdepth 1 -name "*.dmh.dat" -type f 2>/dev/null | wc -l)

if [[ $FILE_COUNT -eq 0 ]]; then
    echo "提示: 目录 '$DIR' 中没有 .dmh.dat 文件"
    exit 0
fi

if [[ $KEEP_COUNT -ge $FILE_COUNT ]]; then
    echo "提示: 要保留 $KEEP_COUNT 个文件，但目录中只有 $FILE_COUNT 个文件"
    echo "不需要删除任何文件"
    exit 0
fi

DELETE_COUNT=$((FILE_COUNT - KEEP_COUNT))

echo "总文件数: $FILE_COUNT"
echo "将保留: $KEEP_COUNT 个文件"
echo "将删除: $DELETE_COUNT 个文件"

# 获取要保留的文件列表
if [[ $SORT_BY_TIME -eq 1 ]]; then
    echo "排序方式: 按修改时间（最新的在前）"
    KEEP_FILES=$(find "$DIR" -maxdepth 1 -name "*.dmh.dat" -type f -printf "%T@ %p\n" 2>/dev/null | \
        sort -rn | \
        head -n "$KEEP_COUNT" | \
        cut -d' ' -f2-)
else
    echo "排序方式: 按文件名中的数字（数字大的在前）"
    KEEP_FILES=$(find "$DIR" -maxdepth 1 -name "*.dmh.dat" -type f -printf "%f\n" 2>/dev/null | \
        awk -F'-' '/^[0-9]+-[0-9]+\..*\.dmh\.dat$/ {printf "%d %s\n", $1, $0}' | \
        sort -rn -k1 | \
        head -n "$KEEP_COUNT" | \
        awk '{print "'"$DIR"'"$2}')
fi

# 检查是否获取到文件
if [[ -z "$KEEP_FILES" ]] && [[ $KEEP_COUNT -gt 0 ]]; then
    echo "错误: 无法获取要保留的文件列表"
    exit 1
fi

# 在dry-run模式下，只显示要保留的文件
if [[ $DRY_RUN -eq 1 ]]; then
    echo ""
    echo "将要保留以下 $KEEP_COUNT 个文件:"
    echo "=========================================="
    echo "$KEEP_FILES" | nl -w3 -s') ' 2>/dev/null
    echo "=========================================="
    echo ""
    echo "dry-run模式: 只显示要保留的文件，不执行删除"
    exit 0
fi

# 实际执行时，获取要删除的文件列表
# 获取所有文件
ALL_FILES=$(find "$DIR" -maxdepth 1 -name "*.dmh.dat" -type f 2>/dev/null)

# 获取要删除的文件列表（所有文件减去要保留的文件）
FILES_TO_DELETE=""
while IFS= read -r file; do
    if [[ -n "$file" ]] && ! echo "$KEEP_FILES" | grep -q "^$file$"; then
        FILES_TO_DELETE+="$file"$'\n'
    fi
done <<< "$ALL_FILES"

# 检查要删除的文件数量
ACTUAL_DELETE_COUNT=$(echo "$FILES_TO_DELETE" | grep -c "[^[:space:]]")

if [[ $ACTUAL_DELETE_COUNT -eq 0 ]]; then
    echo "提示: 没有文件需要删除"
    exit 0
fi

# 显示将要保留的文件
echo ""
echo "将保留以下 $KEEP_COUNT 个文件:"
echo "=========================================="
echo "$KEEP_FILES" | nl -w3 -s') ' 2>/dev/null
echo "=========================================="

# 显示将要删除的文件
echo ""
echo "将要删除以下 $ACTUAL_DELETE_COUNT 个文件:"
echo "=========================================="
echo "$FILES_TO_DELETE" | nl -w3 -s') ' 2>/dev/null
echo "=========================================="

# 确认删除
echo ""
echo "警告: 这将删除 $ACTUAL_DELETE_COUNT 个文件，只保留最新的 $KEEP_COUNT 个文件！"
read -p "确认删除以上文件? (输入 'yes' 确认): " -r
if [[ $REPLY == "yes" ]]; then
    echo "正在删除文件..."
    DELETED_COUNT=0

    while IFS= read -r file; do
        if [[ -n "$file" ]] && [[ -f "$file" ]]; then
            rm -v "$file"
            if [[ $? -eq 0 ]]; then
                ((DELETED_COUNT++))
            fi
        fi
    done <<< "$FILES_TO_DELETE"

    echo "完成! 已删除 $DELETED_COUNT 个文件，保留了 $KEEP_COUNT 个最新文件"
else
    echo "取消删除操作"
fi
