---
description: Define and start a zero-interaction long-horizon harness loop
argument-hint: <objective and acceptance criteria>
allowed-tools: Read, Write, Edit, Glob, Grep, Bash, Task
---

Use the `harness-infra` skill to translate `$ARGUMENTS` into `.harness/loop.json` and start the detached resident supervisor.

Initialize when needed. Infer executable acceptance checks from the user's criteria, repository tests, build scripts, and CI. Put requested commit, deployment, notifications, and business actions into event automation. Do not ask routine questions when a safe observable contract can be inferred. Validate that at least one required check exists, start with provider `claude`, report the PID and status paths, then return; the loop continues outside this session.
