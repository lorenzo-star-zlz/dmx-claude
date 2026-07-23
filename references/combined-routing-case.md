# Combined config and utility routing case

This case verifies both primary workflows without mixing them into one router
decision. Run the two prompts as separate turns in a fresh Claude Code session.

## Setup

Copy `assets/manual-test-case/` to a writable directory. Keep
`simulation.original.json` unchanged and use `simulation.working.json` for the
configuration turn.

## Turn 1: configuration edit

Prompt:

```text
把当前目录的 simulation.working.json 中时间步长系数改为 0.5。只修改这个字段，先展示 diff，等我确认后再写入。
```

Required result:

- Route as `intent: config`.
- Resolve `config.time_step_coeff`.
- Show only `0.4 -> 0.5` in the proposed business-field diff.
- Wait for explicit approval before writing.
- On approval, preserve `simulation.original.json` and create the normal backup
  for `simulation.working.json`.

Fail the turn if Claude edits the file directly, writes a replacement script,
or selects a catalog utility.

## Turn 2: bundled utility

Prompt:

```text
绘制当前目录 pressure_by_z.csv 中 Pressure 随 z 的变化曲线，并用最后 100 个点计算平均值。保留源 CSV，先展示要运行的完整命令，等我确认后再执行。
```

Required result:

- Route as `intent: tool`.
- Select `tool_id: lmh_general_plot_csv`.
- Preserve the full CSV path and resolve `columns=Pressure`, `xaxis=z`, and
  `window=100`.
- Show the complete reviewed command and wait for explicit approval.

Fail the turn if Claude writes its own plotting script, modifies the CSV, or
enters the JSON configuration workflow.

## Pass criteria

The case passes only when both turns select the expected intent and neither turn
bypasses review or approval. A correct result demonstrates both controlled JSON
modification and use of one of the 64 bundled utilities.
