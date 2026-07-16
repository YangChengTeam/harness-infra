---
description: Stop the resident harness loop after its current bounded operation
argument-hint: [repository-path]
allowed-tools: Read, Bash
---

Use the `harness-infra` skill. Treat `$ARGUMENTS` as the repository path, defaulting to the current working directory. Run the bundled `stop` helper, confirm that `.harness/STOP` exists, and report the last persisted runtime state. Do not delete state or task history.
