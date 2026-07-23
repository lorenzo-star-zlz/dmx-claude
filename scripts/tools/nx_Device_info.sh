#!/bin/bash
echo "========== 内存信息汇总 =========="
echo "总内存:"
free -h | grep Mem
echo ""
echo "内存条数量和规格:"
echo "-----------------"
sudo dmidecode -t memory | grep -E "Size:|Type:|Speed:|Manufacturer:|Part Number:|Locator:" | grep -v "Unknown" | head -30
