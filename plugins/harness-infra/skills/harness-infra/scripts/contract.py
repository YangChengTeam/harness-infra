from __future__ import annotations

from pathlib import Path
from typing import Any

from common import atomic_json, read_json, require_harness


def compile_contract(
    contract: dict[str, Any], objective: str, provider: str | None = None,
    acceptance_commands: list[str] | None = None, acceptance_files: list[str] | None = None,
    worker_command: str | None = None, on_success: list[str] | None = None,
    on_failure: list[str] | None = None, on_stall: list[str] | None = None,
    max_iterations: int | None = None, watchdog_stale_minutes: float | None = None,
    intent: str | None = None, milestones: list[str] | None = None,
    validation: list[str] | None = None, acceptance_notes: list[str] | None = None,
    constraints: list[str] | None = None,
) -> dict[str, Any]:
    contract["objective"] = objective
    design = contract.setdefault("design", {})
    design["intent"] = intent or design.get("intent") or objective
    for key, value in {
        "milestones": milestones, "validation": validation,
        "acceptance_notes": acceptance_notes, "constraints": constraints,
    }.items():
        if value is not None:
            design[key] = value
        else:
            design.setdefault(key, [])
    contract.setdefault("orchestration", {
        "auto_decompose": True, "independent_verifier": True,
        "max_subtasks": 8, "parallelism": "safe-write-scopes",
    })
    if provider:
        contract["provider"] = provider
    if worker_command:
        contract["worker"] = {"mode": "command", "command": worker_command}
    elif contract.get("worker", {}).get("mode") == "command":
        contract["worker"] = {"mode": "agent", "command": None}
    if acceptance_commands or acceptance_files:
        checks = []
        for index, value in enumerate(acceptance_commands or []):
            check_id, separator, command = value.partition("=")
            checks.append({
                "id": check_id if separator else f"command-{index + 1}",
                "kind": "command", "command": command if separator else value, "required": True
            })
        for index, value in enumerate(acceptance_files or []):
            checks.append({"id": f"file-{index + 1}", "kind": "file_exists", "path": value, "required": True})
        contract["acceptance"] = checks
    automation = contract.setdefault("automation", {})
    if on_success is not None:
        automation["on_success"] = on_success
    if on_failure is not None:
        automation["on_failure"] = on_failure
    if on_stall is not None:
        automation["on_stall"] = on_stall
    if max_iterations is not None:
        contract.setdefault("limits", {})["max_iterations"] = max_iterations
    if watchdog_stale_minutes is not None:
        contract.setdefault("watchdog", {})["stale_after_minutes"] = watchdog_stale_minutes
    contract["zero_interaction"] = True
    return contract


def configure(
    root: Path, objective: str, provider: str | None = None,
    acceptance_commands: list[str] | None = None, acceptance_files: list[str] | None = None,
    worker_command: str | None = None, on_success: list[str] | None = None,
    on_failure: list[str] | None = None, on_stall: list[str] | None = None,
    max_iterations: int | None = None, watchdog_stale_minutes: float | None = None,
    intent: str | None = None, milestones: list[str] | None = None,
    validation: list[str] | None = None, acceptance_notes: list[str] | None = None,
    constraints: list[str] | None = None,
) -> dict[str, Any]:
    harness = require_harness(root)
    path = harness / "loop.json"
    contract = compile_contract(
        read_json(path, {}), objective, provider, acceptance_commands, acceptance_files,
        worker_command, on_success, on_failure, on_stall, max_iterations,
        watchdog_stale_minutes, intent, milestones, validation, acceptance_notes, constraints,
    )
    atomic_json(path, contract)
    return contract
