# Per-task state and provider adapters

Each new intent is a separately numbered restartable unit at `.harness/tasks/task-NNNNNN/`. Neither a Claude Code session nor a Codex task is authoritative; `{task}/contract.json` and `{task}/state/` are. Never mutate an older task to represent a new intent.

## Creation and queueing

- Allocate task numbers monotonically through `.harness/state/registry.json`.
- Snapshot objective, Loop design, validation, acceptance, automation, limits, and provider into `{task}/contract.json` before execution.
- Generate every required state and log file before changing registry status from `ready` to `running`.
- Allow new tasks to be enqueued while another task is running. The resident supervisor executes queued tasks without requiring user participation and returns to `idle` when the queue is empty.

## Required state

- `task_spec.md`: immutable goal, milestones, and machine-observable success criteria.
- `progress.json`: current provider/adapter, iteration, total findings, acceptance score, status, stale count, and heartbeat.
- `findings.jsonl`: append-only iteration evidence. Never rewrite prior findings.
- `directions_tried.json`: structural directions already attempted; use it to prevent cognitive loops.
- `iteration_log.jsonl`: compact provider-neutral summary for every iteration.

## Required logs

All normalized log lines contain `ts`, `source`, `level`, `event`, and `detail`. Iteration events also contain `provider`, `adapter`, and `iteration`.

- `work.jsonl`: worker output indexes and decisions; decisions use `level=decision`.
- `orchestrator.jsonl`: acceptance, pivots, provider failover, completion, and blocks.
- `heartbeat.jsonl`: loop/watchdog liveness only.
- `providers/<adapter>/iteration-N.log`: raw stdout/stderr for diagnosis; it is not curated context.

## Claude Code adapter

`claude-code.json` uses `CLAUDE.md` and launches `claude -p --permission-mode auto --no-session-persistence --output-format text`. Do not use `--bare`, because it skips plugin and Skill discovery. The prompt points at this task's state directory.

## Codex adapter

`codex.json` uses `AGENTS.md` and launches `codex exec --ephemeral --skip-git-repo-check --sandbox workspace-write -C {root}`. The prompt points at the same provider-neutral task state.

## Recovery and failover

Every iteration is a fresh process. On restart, read `progress.json`, `directions_tried.json`, and the last acceptance result; do not resume provider conversation history. If `provider_fallback` is enabled and repeated provider/authentication failures occur, mark that provider failed and try the other installed adapter. Never treat a provider switch as a new task or discard accumulated state.
