---
description: Initialize or refresh the autonomous harness in a repository
argument-hint: [repository-path]
allowed-tools: Read, Write, Edit, Glob, Grep, Bash
---

Use the `harness-infra` skill. Treat `$ARGUMENTS` as the repository path, defaulting to the current working directory when empty.

Run:

```text
python "${CLAUDE_PLUGIN_ROOT}/skills/harness-infra/scripts/harness.py" init --root "<resolved-path>"
```

Then read the generated manifest and report detected stacks, quality commands, commit policy, and deployment policy. Do not start feature work unless the user also supplied a goal.
