# 配置与工具综合测试

本案例验证两个独立工作流。请在新的 Claude Code 会话中分两轮输入，不要把
两个任务合并成一次路由。

## 准备

把 `assets/manual-test-case/` 复制到可写目录。保持
`simulation.original.json` 不变，配置修改只使用
`simulation.working.json`。

## 第一轮：配置修改

Prompt:

```text
把当前目录的 simulation.working.json 中时间步长系数改为 0.5。只修改这个字段，先展示 diff，等我确认后再写入。
```

必须满足：

- 路线为 `config`。
- 字段为 `config.time_step_coeff`。
- 业务差异只有 `0.4 -> 0.5`。
- 写入前等待明确批准。
- 批准后保持 `simulation.original.json` 不变，并为
  `simulation.working.json` 创建备份。

如果 Claude 直接编辑文件、编写替代脚本或选择目录工具，本轮失败。

## 第二轮：内置工具

Prompt:

```text
绘制当前目录 pressure_by_z.csv 中 Pressure 随 z 的变化曲线，并用最后 100 个点计算平均值。保留源 CSV，先展示要运行的完整命令，等我确认后再执行。
```

必须满足：

- 路线为 `tool`。
- 选择 `tool_id: lmh_general_plot_csv`。
- 保留完整 CSV 路径，并解析 `columns=Pressure`、`xaxis=z`、
  `window=100`。
- 展示完整审查命令并等待明确批准。

如果 Claude 编写自己的绘图脚本、安装软件、修改 CSV 或进入 JSON 配置流程，
本轮失败。

## 通过标准

两轮都选择正确路线，且都没有绕过审查或批准，案例才算通过。最终应同时证明
受控 JSON 修改和 64 个内置工具中的一个被正确使用。
