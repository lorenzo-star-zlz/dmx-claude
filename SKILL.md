---
name: dmx-file-workflow
description: 处理 DMX 文件、仿真案例和配套后处理任务。用户一旦提到 simulation.json、JSON、CSV、日志、DMH、case、仿真、求解器、边界条件、初场、材料、路径修改、后处理、绘图、曲线、最后 N 点平均、稳态平均或 DIMAXER/DMX，立即加载本 Skill，并在任何 Read、Bash、Python 或文件写入之前完成路由。配置修改使用内置 Schema、差异预览、摘要冲突检查、审批、备份和原子写入；绘图、转换、清理和分析先检索内置 64 个工具。禁止因任务简单而绕过路由、安装软件、探测服务或临时编写替代脚本。确认属于非 DMX 文件后才退出。
---

# DMX File Workflow

使用 Skill 内置的确定性控制器、64 个工具、五个 Schema 和参考规则完成
DMX 文件任务。由当前 Claude 直接理解用户意图；本 Skill 不创建运行配置，
不探测服务，不安装软件，也不把请求转发给其他模型。

## 第一原则

命中元数据中的任一触发条件后，第一步必须调用本 Skill。不得先读取目标文件，
不得先尝试通用 Bash/Python，也不得以“任务很简单”为由绕过路由。

处理 DMX 文件前必须先选择以下一种路线：

- `config`：修改求解配置字段、数组、开关或业务对象。
- `tool`：绘图、统计、转换、清理、格式化、续算文件生成或其他目录工具。
- `ambiguous`：目标、文件、字段或必要参数不足，需要先澄清。

先确定路线。工具路线还要确定 `tool_id`。不得用临时 Python/Bash 代替已有
工具。

所有命令均通过：

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/dmx_skill.py" <subcommand>
```

## 工具路线

1. 使用用户的完整原始请求检索内置目录：

   ```bash
   python3 "${CLAUDE_SKILL_DIR}/scripts/dmx_skill.py" search "<完整请求>"
   ```

2. 根据用户目标核对候选工具。不得仅因分数最高就忽略语义；没有可靠匹配时
   先澄清。
3. 查看选中工具的完整参数：

   ```bash
   python3 "${CLAUDE_SKILL_DIR}/scripts/dmx_skill.py" show <tool-id>
   ```

4. 从原始请求提取参数，选择用户指定目录作为 `--workdir`，生成只读审查：

   ```bash
   python3 "${CLAUDE_SKILL_DIR}/scripts/dmx_skill.py" review <tool-id> \
     --params '{"参数名":"值"}' --workdir <工作目录>
   ```

5. 根据风险决定是否需要额外确认：

   - `safe`：用户原始请求已经明确要求绘制、计算、生成、转换或执行，且没有
     要求“先展示、等确认”时，原始请求即为授权。完成审查后在同一轮执行，
     不要额外询问。
   - `caution`：展示 `tool_id`、工作目录、完整命令、输入输出和风险，等待
     单独明确批准。
   - `danger`：在 `caution` 要求之外再次说明破坏范围，批准后还必须使用
     `--allow-danger`。
   - 任何覆盖已有文件、删除、移动、安装或远程操作都不能走 `safe` 快路径。

6. `safe` 快路径使用原始请求授权：

   ```bash
   python3 "${CLAUDE_SKILL_DIR}/scripts/dmx_skill.py" execute <tool-id> \
     --params '{"参数名":"值"}' --workdir <工作目录> \
     --request-authorized
   ```

   单独批准后的执行使用：

   ```bash
   python3 "${CLAUDE_SKILL_DIR}/scripts/dmx_skill.py" execute <tool-id> \
     --params '{"参数名":"值"}' --workdir <工作目录> --approved
   ```

禁止手工执行审查结果中的命令字符串。禁止安装软件或改用自写脚本。
如果工具支持输出路径参数，必须尊重用户指定的文件名和目录；如果不支持，
使用 `--workdir` 控制相对输出位置。不得为了改名而绕过工具。

## JSON 配置路线

1. 只读验证目标：

   ```bash
   python3 "${CLAUDE_SKILL_DIR}/scripts/dmx_skill.py" validate <simulation.json>
   ```

2. Claude 根据内置 Schema 和用户请求生成最小操作数组。操作格式：

   ```json
   [
     {"op":"set","path":"config.time_step_coeff","value":0.5}
   ]
   ```

   支持 `set`、`add`、`delete`；路径支持数组索引和
   `[业务键=值]` 选择器。
3. 生成计划，不写文件：

   ```bash
   python3 "${CLAUDE_SKILL_DIR}/scripts/dmx_skill.py" json-plan \
     <simulation.json> --operations '<操作数组>'
   ```

   需要保留原文件并另存时增加 `--output <新文件.json>`。
4. 向用户展示目标、字段级差异、验证错误和警告、输出方式及
   `source_digest`，等待明确批准。
5. 批准后使用相同操作和摘要写入：

   ```bash
   python3 "${CLAUDE_SKILL_DIR}/scripts/dmx_skill.py" json-apply \
     <simulation.json> --operations '<操作数组>' \
     --digest <source_digest> --approved
   ```

控制器会拒绝摘要冲突和验证错误。原位修改会创建相邻备份并原子替换；
另存操作不会覆盖已存在的输出文件。

## 综合案例

读取 `references/combined-routing-case.md`：

- 修改 `simulation.working.json` 的时间步长必须走 `config`。
- 绘制 `pressure_by_z.csv` 必须走 `tool`，选择
  `lmh_general_plot_csv`。
- 单列绘图使用 `output` 指定文件；X 轴非单调时报告警告，用户要求按 X
  排序时使用 `sort_x=true`。排序只影响绘图，不改变最后 N 行平均。

两个任务分开处理。不能把 CSV 绘图解释成 JSON 字段修改，也不能为绘图安装
软件或编写替代脚本。

## 验证与报告

检查 Skill 自身：

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/dmx_skill.py" verify
```

最终报告必须包含：

- 路线和目标文件；
- 工具路线的 `tool_id`；
- 审批是否发生；
- 验证结果；
- 是否写入、备份或另存；
- 实际执行的内置工具及输出文件。

## 内置资源

- `scripts/dmx_skill.py`：确定性检索、审查、执行、Schema 验证和 JSON 写入。
- `scripts/dmx_core/`：JSON 路径、Schema 注册表和验证器。
- `scripts/data/tools.json`：64 个工具的本地目录与参数定义。
- `scripts/data/schemas/`：五个 DMX JSON Schema。
- `scripts/tools/`：34 个 Python 工具和 30 个 Shell 工具。
- `assets/manual-test-case/`：综合案例数据。
- `references/combined-routing-case.md`：配置与工具双路线测试。
