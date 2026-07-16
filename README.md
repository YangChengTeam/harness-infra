# Harness Infra Skill

这是一个可直接安装到 Claude Code 与 Codex 的 skill/plugin，不是需要部署或 `pip install` 的应用项目。

安装后，用户只负责定义业务 Loop：目标、验证、验收标准和事件自动化。例如：

```text
Loop 意图：持续完成支付回调幂等改造直到稳定。
验证方式：单元测试、契约测试和支付 E2E。
验收标准：所有门禁通过且重复事件只产生一次业务副作用。
成功自动化：提交 Git、部署 staging、运行 smoke test。
失败时：保存日志并继续修复；连续停滞时更换结构性方案。
```

Skill 首次使用时生成 `.harness` 基础设施。此后每一个新的 Loop 意图都会分配连续编号并创建 `.harness/tasks/task-NNNNNN/`，独立保存合同、状态、发现和日志；不会覆盖前一个任务。常驻 supervisor 自动领取队列任务，每轮创建全新 Claude Code/Codex agent，独立运行验收，失败后继续下一轮，停滞后强制转向，直至验收通过或出现无法自行确定的外部硬阻塞。全程默认不需要用户参与。

## 从本地安装

Codex：

```powershell
codex plugin marketplace add D:\2026ai\harness-infra
codex plugin add harness-infra@harness-skills
```

Claude Code：

```powershell
claude plugin marketplace add D:\2026ai\harness-infra
claude plugin install harness-infra@harness-skills
```

安装后新开一个任务，直接用自然语言描述 Loop，不需要调用 Skill 或斜杠命令：

```text
Loop 意图：完成支付回调幂等改造并持续修复直到稳定。
验证方式：单元测试、契约测试、支付沙箱 E2E、重复回调故障注入。
验收标准：所有门禁通过；同一事件重复投递不会产生第二笔业务副作用。
成功自动化：提交 Git、部署 staging、运行 smoke test。
```

Codex/Claude Code 会隐式启用 Harness：不存在时只初始化一次基础设施；每次识别到新意图时自动创建下一个 `task-NNNNNN`，生成 task spec、拆分依赖 DAG、编排 planner/worker/verifier，并立刻加入无人值守执行队列。脚本和 CLI 仅供 Agent 内部执行。

内部编译完成后会先将不可变合同快照到 `.harness/tasks/task-NNNNNN/contract.json`，再立即启动后台 supervisor；已有 supervisor 时只入队，不重复启动。每个任务都生成以下核心文件：

```text
.harness/tasks/task-NNNNNN/
├── contract.json
├── state/
│   ├── task_spec.md
│   ├── progress.json
│   ├── findings.jsonl
│   ├── directions_tried.json
│   └── iteration_log.jsonl
└── logs/
    ├── work.jsonl
    ├── orchestrator.jsonl
    └── heartbeat.jsonl
```

两种 agent 都从同一份任务状态恢复，不依赖聊天历史。任务完成后 supervisor 回到 `idle` 等待下一条新意图。

## 从 GitHub 安装

两边都可以把 `YangChengTeam/harness-infra` 作为 marketplace source：

```powershell
codex plugin marketplace add YangChengTeam/harness-infra
codex plugin add harness-infra@harness-skills

claude plugin marketplace add YangChengTeam/harness-infra
claude plugin install harness-infra@harness-skills
```

如果只想安装 Codex skill 而不安装 plugin，也可以让 `$skill-installer` 从仓库路径 `plugins/harness-infra/skills/harness-infra` 安装。

## 本地开发验证

```powershell
claude plugin validate .\plugins\harness-infra
python Z:\Users\ZK\.codex\skills\.system\plugin-creator\scripts\validate_plugin.py .\plugins\harness-infra
python Z:\Users\ZK\.codex\skills\.system\skill-creator\scripts\quick_validate.py .\plugins\harness-infra\skills\harness-infra
```
