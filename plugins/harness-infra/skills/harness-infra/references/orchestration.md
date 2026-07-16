# Agent orchestration protocol

The public input is the user's ordinary prompt. Compile its Loop intent, validation method, acceptance criteria, and automation into `loop.json`; never require the user to operate Harness commands.

## Roles

| Role | Writes product code | Responsibility |
|---|---:|---|
| Orchestrator | No | Own state, scheduling, gates, Git, deployment |
| Planner | No | Explore repository and create the subtask DAG |
| Worker | Yes | Complete one bounded subtask and run focused checks |
| Verifier | Fixes only after review | Independently test acceptance criteria and inspect diff |
| Evolver | Automation only | Turn repeated evidence into durable infrastructure |
| Guardian | No | Check heartbeat, restart, or nudge |

## Subtask schema

```json
{
  "id": "api-contract",
  "title": "Add the API contract",
  "needs": [],
  "role": "worker",
  "acceptance": ["contract test passes"],
  "write_scope": ["src/api", "tests/contracts"],
  "status": "pending"
}
```

Reject cycles and unknown dependency IDs. Execute items only when every dependency is `completed`. Parallel execution requires non-overlapping `write_scope` values.

At task creation, launch a fresh planner process and require a JSON DAG. If the planner process is unavailable or returns invalid JSON, derive a conservative sequential DAG from `design.milestones`. Each iteration selects one dependency-ready subtask for a fresh worker. A successful worker exit advances scheduling but never completes the Loop; only external acceptance plus the independent verifier can do that.

## Gate policy

Run focused checks during each subtask and the full configured gates before review. A gate failure returns work to a fresh worker session with the failure output. Cap a single direction at 15 rounds or 30 minutes. After repeated failure, change the structure: assumptions, boundaries, test strategy, dependency direction, or environment.

The verifier must inspect command exit codes and the actual diff. A textual worker claim is not evidence. Commit and deploy are downstream consequences of green gates, never substitutes for them.
