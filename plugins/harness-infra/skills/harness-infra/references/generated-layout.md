# Generated repository layout

Create one provider-neutral control plane and one self-contained directory per task:

```text
.harness/
├── HARNESS.md
├── manifest.json
├── loop.json                    # human-owned objective/acceptance/automation
├── workflows/delivery.json
├── policies/risk.json
├── state/
│   ├── registry.json            # task id -> .harness/tasks/<task-id>
│   ├── loop-runtime.json        # resident supervisor state
│   └── loop.lock
├── tasks/<task-id>/
│   ├── state/
│   │   ├── task_spec.md         # goal / milestones / success criteria
│   │   ├── progress.json        # iteration/findings/status/stale/provider
│   │   ├── findings.jsonl       # append-only evidence
│   │   ├── directions_tried.json
│   │   ├── iteration_log.jsonl
│   │   ├── subtasks.json
│   │   └── adapters/
│   │       ├── claude-code.json
│   │       └── codex.json
│   └── logs/
│       ├── work.jsonl
│       ├── orchestrator.jsonl
│       ├── heartbeat.jsonl
│       └── providers/<adapter>/iteration-N.log
├── memory/
│   ├── observations.jsonl
│   └── rules.md
└── logs/                         # supervisor-wide operational logs
```

Also add managed `harness-infra` blocks to root `AGENTS.md` and `CLAUDE.md`. Preserve all content outside those blocks.

Task state is portable between Claude Code and Codex. Raw provider output stays under `logs/providers/`; durable facts, decisions, acceptance results, and heartbeats use the normalized files above. See [task-protocol.md](task-protocol.md).
