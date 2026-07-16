# Generated repository layout

Create one provider-neutral control plane and one self-contained directory per task:

```text
.harness/
├── HARNESS.md
├── manifest.json
├── loop.json                    # internal compile template for the next intent
├── workflows/delivery.json
├── policies/risk.json
├── state/
│   ├── registry.json            # monotonic number + queued/running/terminal tasks
│   ├── loop-runtime.json        # resident supervisor state
│   └── loop.lock
├── tasks/task-NNNNNN/
│   ├── contract.json            # immutable per-intent execution contract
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

Every new Loop intent allocates the next number and creates this complete subtree before work begins. Existing task contracts and state are never reused or overwritten. Task state is portable between Claude Code and Codex. Raw provider output stays under `logs/providers/`; durable facts, decisions, acceptance results, and heartbeats use the normalized files above. See [task-protocol.md](task-protocol.md).
