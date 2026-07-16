from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def diagnose(root: Path) -> dict[str, Any]:
    root = root.resolve()
    harness = root / ".harness"
    required = [
        harness / "manifest.json", harness / "loop.json", harness / "HARNESS.md",
        harness / "workflows" / "delivery.json", harness / "policies" / "risk.json",
        harness / "state" / "registry.json", harness / "memory" / "rules.md",
        root / "AGENTS.md", root / "CLAUDE.md"
    ]
    missing = [str(path) for path in required if not path.exists()]
    invalid = []
    invalid_jsonl = []
    for path in required:
        if path.suffix == ".json" and path.exists():
            try:
                json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as error:
                invalid.append(f"{path}: {error}")
    registry = harness / "state" / "registry.json"
    if registry.exists():
        for item in json.loads(registry.read_text(encoding="utf-8")).get("tasks", []):
            task = harness / "tasks" / item["id"]
            task_required = [
                task / "state" / "task_spec.md", task / "state" / "progress.json",
                task / "state" / "findings.jsonl", task / "state" / "directions_tried.json",
                task / "state" / "iteration_log.jsonl", task / "state" / "adapters" / "claude-code.json",
                task / "state" / "adapters" / "codex.json", task / "logs" / "work.jsonl",
                task / "logs" / "orchestrator.jsonl", task / "logs" / "heartbeat.jsonl",
            ]
            missing.extend(str(path) for path in task_required if not path.exists())
            for path in task_required:
                if path.suffix == ".jsonl" and path.exists():
                    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                        try:
                            json.loads(line)
                        except json.JSONDecodeError as error:
                            invalid_jsonl.append(f"{path}:{number}: {error}")
    return {
        "healthy": not missing and not invalid and not invalid_jsonl, "root": str(root),
        "missing": missing, "invalid_json": invalid, "invalid_jsonl": invalid_jsonl,
    }
