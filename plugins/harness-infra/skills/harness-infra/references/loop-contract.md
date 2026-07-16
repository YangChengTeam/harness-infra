# Loop contract

Humans own `.harness/loop.json`. The runtime may read it but must not weaken or rewrite acceptance during execution.

```json
{
  "schema_version": 1,
  "objective": "Ship the requested behavior",
  "design": {
    "intent": "The user's natural-language Loop intent",
    "milestones": ["Repository-grounded milestone"],
    "validation": ["How behavior will be tested"],
    "acceptance_notes": ["Business-observable success condition"],
    "constraints": ["Business and safety constraints"]
  },
  "provider": "auto",
  "provider_fallback": true,
  "zero_interaction": true,
  "orchestration": {
    "auto_decompose": true,
    "independent_verifier": true,
    "max_subtasks": 8,
    "parallelism": "safe-write-scopes"
  },
  "worker": {
    "mode": "agent",
    "command": null
  },
  "acceptance": [
    {
      "id": "tests",
      "kind": "command",
      "command": "npm test",
      "required": true
    },
    {
      "id": "artifact",
      "kind": "file_exists",
      "path": "dist/index.html",
      "required": true
    }
  ],
  "automation": {
    "before_iteration": [],
    "after_iteration": [],
    "on_failure": [],
    "on_stall": [],
    "on_success": ["git add -A && git commit -m \"harness: accepted\""]
  },
  "limits": {
    "max_iterations": 0,
    "max_runtime_minutes": 0,
    "iteration_timeout_minutes": 30,
    "pause_seconds": 5
  },
  "watchdog": {
    "stale_after_minutes": 120,
    "restart": true
  }
}
```

## Semantics

- `provider`: `auto`, `codex`, or `claude`.
- `design`: lossless compilation of the user's Loop intent, validation method, acceptance language, milestones, and constraints. It becomes `task_spec.md`.
- `orchestration`: planner/worker/verifier policy. Parallel work is allowed only for dependency-ready non-overlapping write scopes.
- `provider_fallback`: after repeated provider/auth failures, try the other installed adapter once; task state remains unchanged.
- `worker.mode`: use `agent` normally. `command` exists for deterministic loops and runtime tests.
- `acceptance`: support `command` and `file_exists`. At least one required check is mandatory.
- `automation`: execute trusted repository-owner commands in order and stop an event chain on first failure.
- `max_iterations` and `max_runtime_minutes`: `0` means unlimited.
- `iteration_timeout_minutes`: caps each worker and each acceptance/automation command.
- `pause_seconds`: delay between unsuccessful iterations.

Completion requires all required acceptance checks and all success automation to pass. A textual agent claim never completes a loop.
