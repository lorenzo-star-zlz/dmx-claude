echo "==== 进程：2026_103_Ubuntu/bin/PostServer 资源占用 ===="
echo "PID        CPU(%)    内存RES(GB)    启动命令"
echo "======================================================="

ps aux | grep '2026_103_Ubuntu/bin/PostServer' | grep -v grep | while read -r line; do
    pid=$(echo "$line" | awk '{print $2}')
    cpu=$(echo "$line" | awk '{print $3}')
    rss_kb=$(echo "$line" | awk '{print $6}')
    cmd=$(echo "$line" | cut -d ' ' -f 11-)
    ram_gb=$(echo "scale=2; $rss_kb / 1024 / 1024" | bc)

    printf "%-10s %-10s %-15s %s\n" "$pid" "$cpu" "$ram_gb" "$cmd"
done
