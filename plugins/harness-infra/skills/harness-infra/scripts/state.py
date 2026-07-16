from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

from common import append_jsonl, atomic_json, atomic_text, now, read_json, require_harness
from provider import adapter_specs


def task_paths(harness: Path, task_id: str) -> dict[str, Path]:
    task = harness / "tasks" / task_id
    return {"task": task, "state": task / "state", "logs": task / "logs"}


def _acquire_registry(harness: Path) -> Path:
    lock = harness / "state" / "registry.lock"
    for _ in range(100):
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            return lock
        except FileExistsError:
            time.sleep(0.05)
    raise RuntimeError("task registry is busy")


def _task_spec(contract: dict[str, Any]) -> str:
    design = contract.get("design", {})
    objective = str(contract["objective"])
    intent = str(design.get("intent") or objective)
    milestones = design.get("milestones") or ["Decompose the objective into repository-grounded subtasks."]
    validation = design.get("validation") or [item.get("id", "required gate") for item in contract["acceptance"]]
    notes = design.get("acceptance_notes") or ["Every required executable gate passes."]
    constraints = design.get("constraints") or ["Do not weaken acceptance or overwrite unrelated work."]
    gates = [f"- `{item.get('id')}`: {item.get('command') or item.get('path')}" for item in contract["acceptance"]]
    sections = [
        "# Task specification", "", "## Loop intent", "", intent, "", "## Objective", "", objective,
        "", "## Milestones", "", *[f"- {item}" for item in milestones], "", "## Validation", "",
        *[f"- {item}" for item in validation], "", "## Acceptance", "", *[f"- {item}" for item in notes],
        *gates, "", "## Constraints", "", *[f"- {item}" for item in constraints], "",
    ]
    return "\n".join(sections)


def create_task(root: Path, contract: dict[str, Any], provider: str = "auto") -> dict[str, Any]:
    harness = require_harness(root)
    goal = str(contract["objective"])
    registry_path = harness / "state" / "registry.json"
    lock = _acquire_registry(harness)
    try:
        registry = read_json(registry_path, {"next_task_number": 1, "tasks": []})
        number = int(registry.get("next_task_number", len(registry.get("tasks", [])) + 1))
        task_id = f"task-{number:06d}"
        while task_paths(harness, task_id)["task"].exists():
            number += 1
            task_id = f"task-{number:06d}"
        paths = task_paths(harness, task_id)
        state, logs = paths["state"], paths["logs"]
        atomic_json(paths["task"] / "contract.json", contract)
        atomic_text(state / "task_spec.md", _task_spec(contract))
        progress = {
            "task_id": task_id, "task_number": number, "goal": goal,
            "status": "ready", "stage": "queued",
            "provider": provider, "adapter": None, "iteration": 0, "total_findings": 0,
            "stale_count": 0, "last_seen": now(), "attention_required": False,
            "acceptance_score": 0, "last_worker_returncode": None,
        }
        atomic_json(state / "progress.json", progress)
        atomic_json(state / "subtasks.json", [])
        atomic_json(state / "directions_tried.json", [])
        atomic_text(state / "findings.jsonl", "")
        atomic_text(state / "iteration_log.jsonl", "")
        for adapter_id, spec in adapter_specs().items():
            atomic_json(state / "adapters" / f"{adapter_id}.json", spec)
        for name in ("work.jsonl", "orchestrator.jsonl", "heartbeat.jsonl"):
            atomic_text(logs / name, "")
        registry["tasks"].append({
            "id": task_id, "number": number, "goal": goal, "status": "ready", "created_at": now(),
            "path": f".harness/tasks/{task_id}",
        })
        registry["next_task_number"] = number + 1
        registry["updated_at"] = now()
        atomic_json(registry_path, registry)
        task_log(root, task_id, "orchestrator", "orchestrator", "decision", "task-enqueued", {
            "task_number": number, "contract": "contract.json", "interaction": "zero"
        })
        return progress
    finally:
        if lock.exists():
            lock.unlink()


def task_log(root: Path, task_id: str, stream: str, source: str, level: str,
             name: str, detail: Any, **fields: Any) -> dict[str, Any]:
    harness = require_harness(root)
    paths = task_paths(harness, task_id)
    if not paths["task"].exists():
        raise FileNotFoundError(f"Unknown task: {task_id}")
    record = {"ts": now(), "source": source, "level": level, "event": name, "detail": detail, **fields}
    append_jsonl(paths["logs"] / f"{stream}.jsonl", record)
    return record


def event(root: Path, task_id: str, level: str, name: str, detail: str) -> dict[str, Any]:
    harness = require_harness(root)
    paths = task_paths(harness, task_id)
    record = task_log(root, task_id, "work", "agent", level, name, detail)
    append_jsonl(paths["state"] / "iteration_log.jsonl", record)
    progress_path = paths["state"] / "progress.json"
    progress = read_json(progress_path)
    progress["last_seen"] = now()
    atomic_json(progress_path, progress)
    return record


def update_progress(root: Path, task_id: str, **changes: Any) -> dict[str, Any]:
    harness = require_harness(root)
    path = task_paths(harness, task_id)["state"] / "progress.json"
    progress = read_json(path)
    if progress is None:
        raise FileNotFoundError(f"Unknown task: {task_id}")
    progress.update(changes)
    progress["last_seen"] = now()
    atomic_json(path, progress)
    registry_path = harness / "state" / "registry.json"
    lock = _acquire_registry(harness)
    try:
        registry = read_json(registry_path, {"next_task_number": 1, "tasks": []})
        for item in registry["tasks"]:
            if item["id"] == task_id:
                item["status"] = progress["status"]
                item["updated_at"] = progress["last_seen"]
                break
        registry["updated_at"] = progress["last_seen"]
        atomic_json(registry_path, registry)
    finally:
        if lock.exists():
            lock.unlink()
    return progress


def set_status(root: Path, task_id: str, status: str, stage: str | None) -> dict[str, Any]:
    return update_progress(root, task_id, status=status, stage=stage)


def status(root: Path, task_id: str | None = None) -> Any:
    harness = require_harness(root)
    if task_id:
        paths = task_paths(harness, task_id)
        return {
            "progress": read_json(paths["state"] / "progress.json"),
            "task_path": str(paths["task"]),
            "logs": str(paths["logs"]),
        }
    return {
        "loop": read_json(harness / "state" / "loop-runtime.json", {"status": "not-started"}),
        "contract": read_json(harness / "loop.json", {}),
        "tasks": read_json(harness / "state" / "registry.json", {"tasks": []}),
    }
