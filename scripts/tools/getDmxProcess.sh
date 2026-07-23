#!/bin/bash


# note
# use pwdx 2278786(PID) to find the parent path


# 使用pgrep查找所有dmxsol进程
all_pids=$(pgrep -f 'dmxsol')

# 过滤掉bash和mpirun包装的进程
dmx_pids=""
for pid in $all_pids; do
    # 获取进程的命令行
    cmdline=$(ps -p $pid -o cmd= 2>/dev/null)

    # 如果命令行为空，跳过
    [ -z "$cmdline" ] && continue

    # 检查是否是bash或mpirun包装的进程
    if [[ "$cmdline" != *"/bin/bash"* ]] && [[ "$cmdline" != *"mpirun"* ]]; then
        # 进一步检查命令是否以dmxsol开头（可能带有路径）
        cmd_first=$(echo "$cmdline" | awk '{print $1}')
        cmd_name=$(basename "$cmd_first" 2>/dev/null)

        if [[ "$cmd_name" == dmxsol* ]]; then
            dmx_pids="$dmx_pids $pid"
        fi
    fi
done

if [ -n "$dmx_pids" ]; then
    echo -e "GPUs, Utilization(), PID, ELAPSED[DD-HH-MM-SS]\t     CMD"

    for p in $dmx_pids; do
        # 获取GPU列表
        gpulist=$(nvidia-smi 2>/dev/null | grep " $p " | awk '{print $2}' | tr -d "\n")

        # 如果上述方法没有找到，尝试更宽松的匹配
        if [ -z "$gpulist" ]; then
            gpulist=$(nvidia-smi 2>/dev/null | grep "$p" | awk '{print $2}' | tr -d "\n")
        fi

        # 获取GPU利用率
        gpuUtil=$(nvidia-smi -a 2>/dev/null | grep -in $p -B 100 | grep Gpu | awk -F ':' '{print $NF}' | tr -d ' \n')

        # 如果上述方法失败，尝试使用nvidia-smi的查询接口
        if [ -z "$gpuUtil" ]; then
            gpuUtil=$(nvidia-smi --query-compute-apps=pid,utilization.gpu --format=csv,noheader 2>/dev/null | grep "$p" | awk -F ',' '{print $2}' | tr -d ' %\n')
        fi

        # 获取进程信息
        processInfo=$(ps -p $p -o pid,etime,cmd 2>/dev/null | grep -v PID)

        if [ -n "$processInfo" ]; then
            # 处理空白的GPU利用率
            if [ -z "$gpuUtil" ]; then
                echo -e "$gpulist  ()  $processInfo"
            else
                echo -e "$gpulist  (\"$gpuUtil\")  $processInfo"
            fi
        fi
    done

    totGpuNo=$(nvidia-smi -a 2>/dev/null | grep dmxsol | wc -l)
    if [ -z "$totGpuNo" ] || [ "$totGpuNo" -eq 0 ]; then
        totGpuNo=0
    fi
    echo -e "\nNumber of Busy GPU cards is $totGpuNo/8"
else
    echo -e "  Warning: No dmx process running"
fi
