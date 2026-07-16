---
description: Check a long-running harness heartbeat and restart a dead supervisor
argument-hint: [repository-path]
allowed-tools: Read, Bash
---

Use the `harness-infra` skill. Treat `$ARGUMENTS` as the repository path, defaulting to the current working directory. Run `watchdog --restart`. The guardian may inspect liveness, terminate a stale supervisor, and restart it, but must not edit product code or task findings.
