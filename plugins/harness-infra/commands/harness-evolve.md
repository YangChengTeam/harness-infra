---
description: Review harness observations and promote verified project rules
argument-hint: [repository-path]
allowed-tools: Read, Write, Edit, Glob, Grep, Bash, Task
---

Use the `harness-infra` skill and the `harness-evolver` agent. Treat `$ARGUMENTS` as the repository path, defaulting to the current working directory.

Inspect task history, failed gates, review findings, observations, and existing automation. Record only repeated evidence-backed candidates, run the deterministic promotion helper, and report what was promoted versus deferred. Prefer implementing a lint rule, test, schema, type, or CI gate over adding prose.
