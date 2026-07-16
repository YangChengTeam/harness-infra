---
name: harness-infra
description: Automatically turn a normal-language long-horizon task into a durable autonomous repository loop. Invoke implicitly when the user's prompt expresses a Loop intent plus validation or acceptance criteria, even when the user never mentions Harness, a skill, or a command. Compile the prompt into a task spec, executable gates, workflow, and subtask DAG; then orchestrate fresh Claude Code or Codex planner/worker/verifier agents until acceptance passes. Also use to inspect, stop, recover, or evolve an existing `.harness` loop. Do not require slash commands or `$harness-infra`, and do not use for ordinary one-off coding.
---

# Harness Infra

Run long-horizon engineering as a durable external loop. The user designs business behavior in an ordinary prompt; Harness compiles and operates it.

Let `<skill-dir>` mean the directory containing this `SKILL.md`.

## Behavioral contract

- Default to zero interaction after the loop contract is ready. Do not enter plan mode, ask routine questions, pause for approval, or end an iteration waiting for feedback.
- Resolve ordinary ambiguity with the safest reversible assumption and log it as `level=decision`.
- Continue until every required acceptance check passes, the user creates a stop request, a user-defined limit is reached, or an external hard block makes execution impossible.
- Treat only missing credentials, denied permissions, unavailable paid/external services, or irreducible conflicting business requirements as hard blocks. Record them and exit `blocked`; do not repeatedly ask.
- Keep worker sessions disposable. Start a fresh Claude Code/Codex process every iteration and inject curated file state; never resume accumulated conversations.

## Natural-language entry

Treat a normal user prompt containing Loop intent, validation, and acceptance as the complete public interface. Do not tell the user to invoke this Skill, call a slash command, or operate `harness.py`.
Never expose internal CLI instructions unless the user explicitly asks to diagnose or operate Harness internals.

Internally, without pausing:

1. initialize `.harness` when absent;
2. compile the prompt into `loop.json.design`, objective, executable acceptance, automation, and limits;
3. preserve the user's business meaning while inferring repository-specific commands;
4. validate the contract and start the provider-matching resident supervisor;
5. return only the compiled Loop summary, task path, PID, and status path.

The runtime creates `task_spec.md`, asks a fresh planner agent for a bounded dependency DAG, assigns ready subtasks to fresh workers, and verifies final acceptance independently. CLI helpers are internal implementation details.

## Initialize

Run from the target repository:

```text
python "<skill-dir>/scripts/harness.py" init --root "."
```

This creates `.harness/loop.json` plus durable state, memory, policies, and managed `AGENTS.md`/`CLAUDE.md` blocks. Use `--refresh` to refresh generated contracts without deleting state. If Python is unavailable, create [references/generated-layout.md](references/generated-layout.md) with native tools.

Each run creates `.harness/tasks/<task-id>/state/` and `/logs/` exactly as described in [references/task-protocol.md](references/task-protocol.md). Both provider adapters are created for every task, so a fresh Claude Code or Codex process can continue from the same files.

## Compile the business-owned loop

Read [references/loop-contract.md](references/loop-contract.md). Translate the user's business description into four things:

1. `objective`: the outcome the loop optimizes.
2. `acceptance`: executable commands or file checks that determine completion independently of the worker.
3. `automation`: commands for before/after iteration, failure, stall, and success events.
4. `limits`: optional cost/time/iteration bounds; zero means continue until accepted.

Infer safe defaults from the repository. Ask nothing when acceptance can be made concrete from tests, build scripts, issue text, or existing CI. If the requested outcome has no observable success condition, create the strongest provisional machine check and record the assumption.

Internally compile the user's prompt with the helper or edit `.harness/loop.json` directly. These commands are not user-facing:

```text
python "<skill-dir>/scripts/harness.py" configure --root "." --objective "<goal>" --intent "<loop intent>" --milestone "<milestone>" --validation "<method>" --acceptance-note "<business criterion>" --accept "tests=<test command>" --accept "e2e=<e2e command>" --on-success "<commit/deploy automation>"
```

Never allow an agent worker to edit acceptance checks during a run. Those checks are user/business-owned infrastructure.

## Start and leave it running

Start the detached resident supervisor immediately after validating the contract:

```text
python "<skill-dir>/scripts/harness.py" start --root "." --provider codex
python "<skill-dir>/scripts/harness.py" start --root "." --provider claude
```

Choose the provider matching the current product unless the contract explicitly selects another. `start` returns after launching the supervisor; the supervisor continues outside the interactive session. Use `loop --once` only for validation or debugging.

When `provider_fallback` is enabled, repeated provider/auth failures may switch from Codex to Claude Code or the reverse. The switch changes only `progress.json.provider` and the active adapter; it never creates a replacement task or resumes chat history.

Each iteration automatically performs:

1. heartbeat and state recovery;
2. planner-generated dependency DAG recovery;
3. optional pre-iteration business automation;
4. one dependency-ready subtask in a fresh worker session;
5. independent executable acceptance evaluation;
6. a fresh verifier audit after the DAG and gates pass;
7. failure/stall/success automation and state persistence.

At two stale iterations, inject a structurally different direction. At four, mark `attention_required` but continue trying diverse directions unless a hard block or configured limit is reached. Keep the guardian separate from worker behavior.

## Operate without interaction

Use:

```text
python "<skill-dir>/scripts/harness.py" status --root "."
python "<skill-dir>/scripts/harness.py" watchdog --root "." --restart
python "<skill-dir>/scripts/harness.py" stop --root "."
```

The resident supervisor restarts failed business loops. Schedule `watchdog --restart` from an OS scheduler, CI schedule, or Codex automation for recovery if the supervisor process itself dies. The watchdog may check liveness, stop a stale supervisor, and restart it; it must not do worker tasks.

Do not stop merely because an agent produced a summary or question. Treat that as a non-progress iteration and continue with a fresh agent.

## Accept, automate, and evolve

Acceptance is valid only when all required external checks pass and every `on_success` automation command exits successfully. Put scoped Git commit, push, deployment, notifications, or downstream business actions in `on_success`; put diagnostics and cleanup in failure/stall hooks.

After completion, internally record repeated friction with evidence and deterministic verification, then promote only after the configured threshold:

```text
python "<skill-dir>/scripts/harness.py" observe --root "." --symptom "<failure>" --rule "<automation>" --evidence "<run>" --verification "<check>"
python "<skill-dir>/scripts/harness.py" evolve --root "."
```

Read [references/evolution-policy.md](references/evolution-policy.md). Prefer schema, types, lint, tests, E2E, and CI over prose. Project evolution stays reviewable inside `.harness`; never mutate the installed skill automatically.
