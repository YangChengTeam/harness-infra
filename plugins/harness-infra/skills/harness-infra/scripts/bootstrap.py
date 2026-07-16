from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from common import atomic_json, atomic_text, managed_block, now, read_json


RULES = """# Autonomous harness contract

- Read `.harness/HARNESS.md`, `.harness/manifest.json`, `.harness/loop.json`, and runtime state before work.
- During an active loop, never ask routine questions or wait for feedback; make reversible assumptions and log decisions.
- Treat the user's ordinary prompt as the Loop design; do not require Harness commands or explicit Skill invocation.
- Treat `.harness/loop.json` acceptance and automation as human-owned and immutable to workers.
- Generate `task_spec.md` and a dependency DAG before product work; assign only dependency-ready subtasks.
- Use fresh, non-resumed planner, worker, and verifier processes; evaluate acceptance outside the worker.
- Run configured validation before success automation, commit, or deployment.
- Persist each new intent under its own `.harness/tasks/task-NNNNNN/state` and `/logs`; conversation memory is not authoritative.
- Read `.harness/memory/rules.md` and apply promoted project knowledge.
- After two stale iterations, change a structural assumption and record the new direction; continue until accepted or hard-blocked.
- Never weaken a quality gate, overwrite unrelated changes, force-push, or deploy with failed gates.
"""


def detect(root: Path) -> dict[str, Any]:
    commands = {"lint": None, "test": None, "build": None, "e2e": None, "deploy": None}
    stacks = []
    package = root / "package.json"
    if package.exists():
        stacks.append("node")
        try:
            scripts = json.loads(package.read_text(encoding="utf-8")).get("scripts", {})
        except (OSError, json.JSONDecodeError):
            scripts = {}
        for key, names in {"lint": ("lint",), "test": ("test",), "build": ("build",), "e2e": ("test:e2e", "e2e")}.items():
            name = next((candidate for candidate in names if candidate in scripts), None)
            commands[key] = f"npm run {name}" if name else None
    if (root / "pyproject.toml").exists() or (root / "requirements.txt").exists():
        stacks.append("python")
        commands["test"] = commands["test"] or ("python -m pytest" if (root / "tests").exists() else None)
    if (root / "Cargo.toml").exists():
        stacks.append("rust")
        commands.update({"lint": "cargo clippy --all-targets", "test": "cargo test", "build": "cargo build"})
    if (root / "go.mod").exists():
        stacks.append("go")
        commands.update({"lint": "go vet ./...", "test": "go test ./...", "build": "go build ./..."})
    if (root / "vercel.json").exists():
        commands["deploy"] = "npx vercel --prod --yes"
    elif (root / "wrangler.toml").exists() or (root / "wrangler.jsonc").exists():
        commands["deploy"] = "npx wrangler deploy"
    return {"stacks": stacks or ["unknown"], "commands": commands}


def acceptance_for(detection: dict[str, Any]) -> list[dict[str, Any]]:
    checks = []
    for name in ("lint", "test", "build", "e2e"):
        command = detection["commands"].get(name)
        if command:
            checks.append({"id": name, "kind": "command", "command": command, "required": True})
    return checks


def initialize(root: Path, refresh: bool = False) -> dict[str, Any]:
    root = root.resolve()
    harness = root / ".harness"
    detection = detect(root)
    manifest = {
        "schema_version": 1,
        "generated_by": "harness-infra-skill",
        "updated_at": now(),
        "mode": "agent-native",
        "project": detection,
        "autonomy": {
            "zero_interaction": True,
            "max_parallel_agents": 4,
            "max_rounds_per_agent": 15,
            "stale_after_minutes": 120,
            "forced_pivot_after": 2,
            "human_attention_after": 4,
            "commit_after_green": True,
            "deploy_after_green": bool(detection["commands"]["deploy"]),
        },
    }
    atomic_json(harness / "manifest.json", manifest)
    atomic_json(harness / "workflows" / "delivery.json", {
        "name": "delivery",
        "stages": [
            {"id": "heartbeat", "owner": "supervisor", "gate": "state persisted"},
            {"id": "before_iteration", "owner": "automation", "gate": "commands recorded"},
            {"id": "plan", "owner": "fresh-planner", "gate": "valid dependency DAG"},
            {"id": "work", "owner": "fresh-worker", "gate": "one ready subtask per iteration"},
            {"id": "acceptance", "owner": "external-evaluator", "gate": "all required checks pass"},
            {"id": "verify", "owner": "fresh-verifier", "gate": "diff and evidence audited"},
            {"id": "pivot", "owner": "supervisor", "gate": "direction diversity after stall"},
            {"id": "success", "owner": "automation", "gate": "all success commands pass"},
            {"id": "repeat_or_stop", "owner": "supervisor", "gate": "accepted, stopped, limited, or hard-blocked"}
        ]
    })
    atomic_json(harness / "policies" / "risk.json", {
        "allow": ["read", "plan", "edit", "lint", "test", "build", "e2e", "review"],
        "gated": ["commit", "deploy"],
        "deny": ["weaken-gate", "overwrite-unrelated", "destructive-reset", "force-push"]
    })
    loop_path = harness / "loop.json"
    if not loop_path.exists():
        atomic_json(loop_path, {
            "schema_version": 1,
            "objective": "",
            "design": {
                "intent": "", "milestones": [], "validation": [],
                "acceptance_notes": [], "constraints": []
            },
            "provider": "auto",
            "provider_fallback": True,
            "zero_interaction": True,
            "orchestration": {
                "auto_decompose": True, "independent_verifier": True,
                "max_subtasks": 8, "parallelism": "safe-write-scopes"
            },
            "worker": {"mode": "agent", "command": None},
            "acceptance": acceptance_for(detection),
            "automation": {
                "before_iteration": [], "after_iteration": [],
                "on_failure": [], "on_stall": [], "on_success": []
            },
            "limits": {
                "max_iterations": 0, "max_runtime_minutes": 0,
                "iteration_timeout_minutes": 30, "pause_seconds": 5
            },
            "watchdog": {"stale_after_minutes": 120, "restart": True}
        })
    if not (harness / "state" / "registry.json").exists():
        atomic_json(harness / "state" / "registry.json", {
            "next_task_number": 1, "tasks": [], "updated_at": now()
        })
    for relative, initial in {
        "memory/observations.jsonl": "",
        "memory/rules.md": "# Promoted harness rules\n\nNo rule has met the evidence threshold.\n",
        "logs/heartbeat.jsonl": "",
        ".gitignore": "logs/supervisor.log\nstate/loop.lock\nstate/registry.lock\nstate/supervisor-start.lock\ntasks/*/logs/providers/\n",
    }.items():
        path = harness / relative
        if not path.exists():
            atomic_text(path, initial)
    atomic_text(harness / "HARNESS.md", _harness_doc(detection))
    managed_block(root / "AGENTS.md", "harness-infra", RULES)
    managed_block(root / "CLAUDE.md", "harness-infra", RULES)
    return {"status": "refreshed" if refresh else "initialized", "root": str(root), "detection": detection}


def _harness_doc(detection: dict[str, Any]) -> str:
    return f"""# Repository harness

This directory is the durable control plane for agent work. The installed `harness-infra` skill is the executable protocol. Humans provide each Loop intent, validation method, and acceptance criteria; the runtime snapshots that contract per task and owns execution state.

Detected stacks: {', '.join(detection['stacks'])}

## Lifecycle

Each new business intent is compiled through the internal `loop.json` template, enqueued as the next numbered task, and started automatically. The resident supervisor stays alive across tasks, launches a fresh agent each iteration, evaluates acceptance independently, pivots after stalls, and continues without interaction until acceptance passes or an external hard block occurs.

Every intent creates `.harness/tasks/task-NNNNNN/` with an immutable `contract.json`. Its `state/` is provider-neutral and its `logs/` normalizes Claude Code and Codex activity. Adapter descriptors under `state/adapters/` make provider changes recoverable without resuming a chat session.

## Invariants

- State files outrank conversation memory.
- Worker and verifier must be different agent sessions when possible.
- A stalled direction cannot be repeated after the pivot threshold.
- Generated knowledge requires repeated evidence and a verification mechanism.
"""
