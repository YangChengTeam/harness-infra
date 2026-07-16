from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from checks import run_command
from common import atomic_json, atomic_text, read_json
from provider import Result, adapter_id, run_agent
from state import task_log, task_paths


def _fallback_plan(contract: dict[str, Any]) -> list[dict[str, Any]]:
    milestones = contract.get("design", {}).get("milestones") or [contract["objective"]]
    tasks = []
    for index, title in enumerate(milestones[:8], 1):
        tasks.append({
            "id": f"task-{index}", "title": str(title),
            "needs": [f"task-{index - 1}"] if index > 1 else [], "role": "worker",
            "acceptance": contract.get("design", {}).get("validation", []),
            "write_scope": [], "status": "pending", "attempts": 0,
        })
    return tasks


def _parse_plan(output: str, maximum: int) -> list[dict[str, Any]]:
    start, end = output.find("["), output.rfind("]")
    if start < 0 or end <= start:
        raise ValueError("planner returned no JSON array")
    raw = json.loads(output[start:end + 1])
    if not isinstance(raw, list) or not raw:
        raise ValueError("planner returned an empty plan")
    tasks, identifiers = [], set()
    for index, item in enumerate(raw[:maximum], 1):
        if not isinstance(item, dict):
            raise ValueError("planner item is not an object")
        identifier = re.sub(r"[^a-z0-9-]+", "-", str(item.get("id") or f"task-{index}").lower()).strip("-")
        identifier = identifier or f"task-{index}"
        if identifier in identifiers:
            raise ValueError("planner returned duplicate ids")
        identifiers.add(identifier)
        tasks.append({
            "id": identifier, "title": str(item.get("title") or identifier),
            "needs": [str(value) for value in item.get("needs", [])], "role": "worker",
            "acceptance": [str(value) for value in item.get("acceptance", [])],
            "write_scope": [str(value) for value in item.get("write_scope", [])],
            "status": "pending", "attempts": 0,
        })
    if any(need not in identifiers for task in tasks for need in task["needs"]):
        raise ValueError("planner returned an unknown dependency")
    pending, resolved = {task["id"]: set(task["needs"]) for task in tasks}, set()
    while pending:
        ready = [key for key, needs in pending.items() if needs <= resolved]
        if not ready:
            raise ValueError("planner returned a dependency cycle")
        for key in ready:
            resolved.add(key)
            del pending[key]
    return tasks


def plan_task(provider: str, root: Path, harness: Path, contract: dict[str, Any],
              task_id: str, timeout: int) -> list[dict[str, Any]]:
    config = contract.get("orchestration", {})
    maximum = max(1, min(12, int(config.get("max_subtasks", 8))))
    result = None
    if config.get("auto_decompose", True) and contract.get("worker", {}).get("mode") != "command":
        prompt = f"""Act as the fresh planner for Harness task {task_id} in {root}.
Read `.harness/tasks/{task_id}/state/task_spec.md`, repository guidance, tests, and architecture.
Return only a JSON array of at most {maximum} cohesive implementation subtasks. Each object must contain:
id, title, needs (ids), acceptance (observable evidence), and write_scope (paths).
Create a dependency DAG, keep scopes non-overlapping where possible, and do not edit product code.
"""
        result = run_agent(provider, root, prompt, timeout)
    try:
        tasks = _parse_plan(result.stdout, maximum) if result and result.returncode == 0 else _fallback_plan(contract)
    except (ValueError, json.JSONDecodeError):
        tasks = _fallback_plan(contract)
    atomic_json(task_paths(harness, task_id)["state"] / "subtasks.json", tasks)
    if result:
        adapter = adapter_id(provider)
        raw = task_paths(harness, task_id)["logs"] / "providers" / adapter / "planner.log"
        atomic_text(raw, result.stdout + ("\n[stderr]\n" + result.stderr if result.stderr else ""))
    task_log(root, task_id, "orchestrator", "planner", "decision", "plan-created",
             {"subtasks": len(tasks), "fallback": not result or result.returncode != 0})
    return tasks


def ready_subtask(harness: Path, task_id: str) -> dict[str, Any] | None:
    tasks = read_json(task_paths(harness, task_id)["state"] / "subtasks.json", [])
    completed = {task["id"] for task in tasks if task["status"] == "completed"}
    return next((task for task in tasks if task["status"] == "pending" and set(task["needs"]) <= completed), None)


def plan_complete(harness: Path, task_id: str) -> bool:
    tasks = read_json(task_paths(harness, task_id)["state"] / "subtasks.json", [])
    return bool(tasks) and all(task["status"] == "completed" for task in tasks)


def worker_prompt(root: Path, contract: dict[str, Any], state: dict[str, Any],
                  task_id: str, subtask: dict[str, Any] | None) -> str:
    assignment = json.dumps(subtask, ensure_ascii=False) if subtask else "acceptance remediation"
    return f"""You are one fresh worker in a zero-interaction Harness workflow.
Repository: {root}
Task: {task_id}; iteration: {state['iteration'] + 1}
Assigned subtask: {assignment}
Loop objective: {contract['objective']}
Required acceptance: {json.dumps(contract['acceptance'], ensure_ascii=False)}
Previous acceptance: {json.dumps(state.get('last_acceptance', {}), ensure_ascii=False)[-6000:]}
Directions tried: {json.dumps(state.get('directions_tried', []), ensure_ascii=False)}
Required pivot: {state.get('pivot_directive') or 'none'}

Read the task spec, subtasks, repository guidance, promoted rules, and relevant code. Complete the assigned
subtask, run focused validation, and leave evidence for the external evaluator. Never ask the user, resume a
prior session, edit loop.json, weaken acceptance, commit, or deploy. Log reversible assumptions as decisions.
"""


def run_worker(provider: str, root: Path, contract: dict[str, Any], state: dict[str, Any],
               task_id: str, subtask: dict[str, Any] | None, timeout: int) -> Result:
    worker = contract.get("worker", {"mode": "agent"})
    if worker.get("mode") == "command":
        command = str(worker.get("command") or "")
        return run_command(command, root, timeout) if command else Result(2, "", "worker.command is empty")
    return run_agent(provider, root, worker_prompt(root, contract, state, task_id, subtask), timeout)


def finish_subtask(harness: Path, task_id: str, subtask: dict[str, Any] | None, worker: Result) -> None:
    if not subtask:
        return
    path = task_paths(harness, task_id)["state"] / "subtasks.json"
    tasks = read_json(path, [])
    for task in tasks:
        if task["id"] == subtask["id"]:
            task["attempts"] = int(task.get("attempts", 0)) + 1
            if worker.returncode == 0:
                task["status"] = "completed"
                task["evidence"] = "worker exited successfully; final acceptance remains external"
    atomic_json(path, tasks)


def verify_completion(provider: str, root: Path, harness: Path, contract: dict[str, Any],
                      task_id: str, acceptance: dict[str, Any], timeout: int) -> dict[str, Any]:
    if contract.get("worker", {}).get("mode") == "command" or not contract.get("orchestration", {}).get("independent_verifier", True):
        return {"passed": True, "returncode": 0, "output": "VERDICT: PASS"}
    prompt = f"""Act as an independent verifier for Harness task {task_id} in {root}.
Read the task spec, actual repository diff, work logs, and this external gate result:
{json.dumps(acceptance, ensure_ascii=False)}
Do not trust worker claims and do not modify files. Audit business acceptance, tests, risks, and unrelated
changes. End with exactly `VERDICT: PASS` or `VERDICT: FAIL` and a concise evidence summary.
"""
    result = run_agent(provider, root, prompt, timeout)
    adapter = adapter_id(provider)
    raw = task_paths(harness, task_id)["logs"] / "providers" / adapter / "verifier.log"
    atomic_text(raw, result.stdout + ("\n[stderr]\n" + result.stderr if result.stderr else ""))
    passed = result.returncode == 0 and "VERDICT: PASS" in result.stdout
    detail = {"passed": passed, "returncode": result.returncode, "raw_log": str(raw)}
    task_log(root, task_id, "orchestrator", "verifier", "info" if passed else "warn", "verification", detail)
    return {**detail, "output": (result.stdout + result.stderr)[-4000:]}
