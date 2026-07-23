#!/bin/bash

# 用法：
# ./reorganize_turbo_mesh.sh  obj目录路径  后缀名
# 示例：
# ./reorganize_turbo_mesh.sh  ./obj  org
# 输出：
# ../turbo_mesh_vol_org
# ../turbo_mesh_bc_org

# ===================== 检查参数 =====================
if [ $# -ne 2 ]; then
    echo "用法：$0 <obj目录> <后缀名>"
    echo "示例：$0 ./obj org"
    exit 1
fi

OBJ_DIR="$1"
SUFFIX="$2"

# ===================== 输出目录（与 obj 同级） =====================
BASE_DIR=$(dirname "$OBJ_DIR")
VOL_DIR="${BASE_DIR}/turbo_mesh_vol_${SUFFIX}"
BC_DIR="${BASE_DIR}/turbo_mesh_bc_${SUFFIX}"

# 创建目录
mkdir -p "$VOL_DIR" "$BC_DIR"

echo "========================================"
echo "  开始整理涡轮网格"
echo "  OBJ目录：$OBJ_DIR"
echo "  输出体网格：$VOL_DIR"
echo "  输出边界：$BC_DIR"
echo "========================================"

# ---------------------- 复制 体网格 ----------------------
find "$OBJ_DIR" -type f -name "row_*_flux_1_Main.vtu" | while read -r f; do
    echo "VOL: $(basename "$f")"
    cp -v "$f" "$VOL_DIR/"
done

# ---------------------- 复制 边界网格 ----------------------
find "$OBJ_DIR" -type f -name "row_*_flux_1_Main_*.vtu" | while read -r f; do
    echo "BC:  $(basename "$f")"
    cp -v "$f" "$BC_DIR/"
done

echo -e "\n========================================"
echo "✅ 整理完成！"
echo "========================================"
