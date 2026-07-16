---
description: Diagnose resident loop state, heartbeat, and hard blocks
argument-hint: [repository-path]
allowed-tools: Read, Glob, Grep, Bash
---

Use the `harness-infra` skill. Run its `doctor` and `status` helpers for the requested repository. Inspect the supervisor PID, loop heartbeat, iteration, acceptance score, stale count, tried directions, hard block, and whether human attention is flagged. Report health without pausing or modifying product code.
