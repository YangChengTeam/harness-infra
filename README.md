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

Skill 会生成 `.harness/loop.json`、持久状态、心跳和项目规则，并启动脱离当前聊天的常驻 supervisor。Supervisor 每轮创建全新 Claude Code/Codex agent，独立运行验收，失败后继续下一轮，停滞后强制转向，直至验收通过、用户停止、达到用户定义的限制，或出现外部硬阻塞。循环过程中默认不向用户提问。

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

Codex/Claude Code 会隐式启用 Harness，内部初始化 `.harness`、生成 task spec、拆分依赖 DAG、编排 planner/worker/verifier，并启动长程循环。脚本和 CLI 仅供 Agent 内部执行。

内部编译完成后会立即启动后台 supervisor 并返回 PID，不需要保持聊天窗口。每个任务生成 `.harness/tasks/<task-id>/state/` 与 `/logs/`，并同时写入 Claude Code、Codex adapter；两种 agent 都从同一份任务状态恢复，不依赖聊天历史。`.harness/state/loop-runtime.json` 保存 supervisor 运行状态。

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
