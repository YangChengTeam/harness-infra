from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from checks import automate, evaluate, run_command
from common import append_jsonl, atomic_json, atomic_text, now, read_json, require_harness
from provider import Result, run_agent, select
from state import create_task, task_log, task_paths
from task_runtime import fallback_provider, record_iteration, sync_task

TERMINAL = {"completed", "stopped", "blocked", "limit_reached"}

def _runtime_path(harness: Path) -> Path:
    return harness / "state" / "loop-runtime.json"

def _load_contract(harness: Path) -> dict[str, Any]:
    contract = read_json(harness / "loop.json", {})
    if not str(contract.get("objective", "")).strip():
        raise ValueError("loop.json requires a non-empty objective")
    checks = contract.get("acceptance", [])
    if not checks or not any(item.get("required", True) for item in checks):
        raise ValueError("loop.json requires at least one required acceptance check")
    if contract.get("zero_interaction") is not True:
        raise ValueError("zero_interaction must remain true for autonomous loop mode")
    return contract

def _pid_alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError):
        return False

def _acquire(harness: Path) -> Path:
    lock = harness / "state" / "loop.lock"
    if lock.exists():
        existing = read_json(lock, {})
        if _pid_alive(existing.get("pid")):
            raise RuntimeError(f"Loop already running with PID {existing['pid']}")
        lock.unlink()
    lock.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump({"pid": os.getpid(), "started_at": now()}, handle)
    return lock

def _prompt(root: Path, contract: dict[str, Any], state: dict[str, Any], task_id: str) -> str:
    last = json.dumps(state.get("last_acceptance", {}), ensure_ascii=False)[-6000:]
    directions = json.dumps(state.get("directions_tried", []), ensure_ascii=False)
    pivot = state.get("pivot_directive", "")
    return f"""You are one fresh worker iteration in a zero-interaction long-running harness.

Objective: {contract['objective']}
Repository: {root}
Task ID: {task_id}
Iteration: {state['iteration'] + 1}
Acceptance contract: {json.dumps(contract['acceptance'], ensure_ascii=False)}
Previous acceptance result: {last}
Previous automation result: {json.dumps(state.get('last_automation', []), ensure_ascii=False)[-3000:]}
Directions already tried: {directions}
Required pivot: {pivot or 'none'}

Read `.harness/HARNESS.md`, `.harness/manifest.json`, `.harness/memory/rules.md`, and
`.harness/tasks/{task_id}/state/` first. Append meaningful findings and decisions to the task logs.
Make the strongest safe progress toward the objective. Inspect and modify the repository, run focused checks,
and leave it ready for the external acceptance evaluator. Never ask the user a question and never wait for
feedback. Resolve ordinary ambiguity with the safest reversible assumption and log it as a decision. If a
credential, permission, or unavailable external service makes progress impossible, report the exact hard block.
Do not commit or deploy; the supervisor owns success automation. Do not weaken acceptance checks.
"""


def _run_worker(provider: str, root: Path, contract: dict[str, Any], state: dict[str, Any], task_id: str, timeout: int) -> Result:
    worker = contract.get("worker", {"mode": "agent"})
    if worker.get("mode") == "command":
        command = str(worker.get("command") or "")
        if not command:
            return Result(2, "", "worker.command is empty")
        return run_command(command, root, timeout)
    return run_agent(provider, root, _prompt(root, contract, state, task_id), timeout)


def _write_state(path: Path, state: dict[str, Any], **changes: Any) -> dict[str, Any]:
    state.update(changes)
    state["last_seen"] = now()
    atomic_json(path, state)
    return state


def run_loop(root: Path, provider_override: str | None = None, once: bool = False) -> dict[str, Any]:
    root = root.resolve()
    harness = require_harness(root)
    contract = _load_contract(harness)
    provider = select(provider_override or contract.get("provider", "auto")) if contract.get("worker", {}).get("mode") != "command" else "command"
    lock = _acquire(harness)
    runtime_path = _runtime_path(harness)
    previous = read_json(runtime_path, {})
    new_run = not previous.get("task_id") or previous.get("status") in TERMINAL
    task_id = previous.get("task_id")
    if new_run:
        task_id = create_task(root, contract["objective"], provider)["task_id"]
    state = {
        "status": "running", "provider": provider, "pid": os.getpid(),
        "supervisor_pid": previous.get("supervisor_pid"), "task_id": task_id,
        "iteration": 0 if new_run else int(previous.get("iteration", 0)),
        "best_score": -1 if new_run else int(previous.get("best_score", -1)),
        "stale_count": 0 if new_run else int(previous.get("stale_count", 0)),
        "provider_failures": 0 if new_run else int(previous.get("provider_failures", 0)),
        "failed_providers": [] if new_run else previous.get("failed_providers", []),
        "total_findings": 0 if new_run else int(previous.get("total_findings", 0)),
        "directions_tried": [] if new_run else previous.get("directions_tried", []),
        "started_at": now() if new_run else previous.get("started_at", now()), "attention_required": False
    }
    _write_state(runtime_path, state)
    sync_task(root, task_id, state, "running")
    log_path = harness / "logs" / "loop.jsonl"
    limits = contract.get("limits", {})
    timeout = int(float(limits.get("iteration_timeout_minutes", 30)) * 60)
    started = time.monotonic()
    try:
        while True:
            if (harness / "STOP").exists():
                result = _write_state(runtime_path, state, status="stopped", stopped_at=now())
                sync_task(root, task_id, state, "stopped")
                return result
            max_iterations = int(limits.get("max_iterations", 0))
            max_minutes = float(limits.get("max_runtime_minutes", 0))
            if max_iterations and state["iteration"] >= max_iterations:
                result = _write_state(runtime_path, state, status="limit_reached", attention_required=True)
                sync_task(root, task_id, state, "limit_reached")
                return result
            if max_minutes and (time.monotonic() - started) / 60 >= max_minutes:
                result = _write_state(runtime_path, state, status="limit_reached", attention_required=True)
                sync_task(root, task_id, state, "limit_reached")
                return result

            state["iteration"] += 1
            _write_state(runtime_path, state, status="running")
            heartbeat = {"ts": now(), "source": "loop", "level": "info", "event": "alive", "detail": "iteration started", "iteration": state["iteration"]}
            append_jsonl(harness / "logs" / "heartbeat.jsonl", heartbeat)
            append_jsonl(task_paths(harness, task_id)["logs"] / "heartbeat.jsonl", heartbeat)
            automate(contract.get("automation", {}).get("before_iteration", []), root, timeout)
            worker = _run_worker(provider, root, contract, state, task_id, timeout)
            acceptance = evaluate(contract["acceptance"], root, timeout)
            state["last_acceptance"] = acceptance
            state["last_worker_returncode"] = worker.returncode
            state["last_worker_output"] = (worker.stdout + worker.stderr)[-4000:]
            state["provider_failures"] = state.get("provider_failures", 0) + 1 if worker.returncode != 0 else 0
            record_iteration(root, harness, task_id, state, worker, acceptance)
            append_jsonl(log_path, {"ts": now(), "iteration": state["iteration"], "worker": worker.returncode, "acceptance": acceptance})

            success_automation = []
            if acceptance["passed"]:
                success_automation = automate(contract.get("automation", {}).get("on_success", []), root, timeout)
            state["last_automation"] = success_automation
            automation_green = all(item["returncode"] == 0 for item in success_automation)
            automate(contract.get("automation", {}).get("after_iteration", []), root, timeout)
            if acceptance["passed"] and automation_green:
                result = _write_state(runtime_path, state, status="completed", completed_at=now(), success_automation=success_automation)
                sync_task(root, task_id, state, "completed")
                task_log(root, task_id, "orchestrator", "orchestrator", "info", "completed", success_automation)
                return result

            hard_markers = ("authentication", "not logged in", "credential", "permission denied", "quota", "billing")
            worker_error = (worker.stdout + worker.stderr).lower()
            if state["provider_failures"] >= 3 and any(marker in worker_error for marker in hard_markers):
                fallback = fallback_provider(state, contract)
                if fallback:
                    previous_provider, state["provider"], provider = state["provider"], fallback, fallback
                    state["provider_failures"] = 0
                    task_log(root, task_id, "orchestrator", "orchestrator", "warn", "provider-failover",
                             {"from": previous_provider, "to": fallback, "reason": "provider/authentication failure"})
                    _write_state(runtime_path, state)
                    sync_task(root, task_id, state)
                    continue
                result = _write_state(runtime_path, state, status="blocked", attention_required=True,
                                      block_reason="all available providers failed", blocked_at=now())
                sync_task(root, task_id, state, "blocked")
                task_log(root, task_id, "orchestrator", "orchestrator", "error", "blocked", result["block_reason"])
                return result

            automate(contract.get("automation", {}).get("on_failure", []), root, timeout)
            score = int(acceptance["score"])
            if score > state["best_score"]:
                state["best_score"], state["stale_count"] = score, 0
            else:
                state["stale_count"] += 1
            if state["stale_count"] >= 2:
                direction = f"pivot-{state['iteration']}: change a structural assumption; do not repeat the previous tactic"
                if direction not in state["directions_tried"]:
                    state["directions_tried"].append(direction)
                    atomic_json(task_paths(harness, task_id)["state"] / "directions_tried.json", state["directions_tried"])
                state["pivot_directive"] = direction
                automate(contract.get("automation", {}).get("on_stall", []), root, timeout)
            state["attention_required"] = state["stale_count"] >= 4
            _write_state(runtime_path, state)
            sync_task(root, task_id, state)
            if once:
                result = _write_state(runtime_path, state, status="paused")
                sync_task(root, task_id, state, "paused")
                return result
            time.sleep(max(0, float(limits.get("pause_seconds", 5))))
    finally:
        if lock.exists():
            lock.unlink()


def start_detached(root: Path, provider: str | None, script: Path) -> dict[str, Any]:
    harness = require_harness(root)
    contract = _load_contract(harness)
    chosen = provider
    if contract.get("worker", {}).get("mode") != "command":
        chosen = select(provider or contract.get("provider", "auto"))
    stop = harness / "STOP"
    if stop.exists():
        stop.unlink()
    runtime = read_json(_runtime_path(harness), {})
    if runtime.get("status") in ("starting", "running") and _pid_alive(runtime.get("supervisor_pid")):
        return {"status": "already-running", "pid": runtime["supervisor_pid"]}
    log = (harness / "logs" / "supervisor.log").open("a", encoding="utf-8")
    command = [sys.executable, str(script), "supervise", "--root", str(root)]
    if chosen and chosen != "command":
        command += ["--provider", chosen]
    kwargs: dict[str, Any] = {"cwd": root, "stdout": log, "stderr": log}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    process = subprocess.Popen(command, **kwargs)
    log.close()
    runtime.update({"status": "starting", "supervisor_pid": process.pid, "last_seen": now()})
    atomic_json(_runtime_path(harness), runtime)
    return {"status": "started", "pid": process.pid, "root": str(root)}


def supervise(root: Path, provider: str | None = None) -> dict[str, Any]:
    harness = require_harness(root)
    runtime_path = _runtime_path(harness)
    while not (harness / "STOP").exists():
        try:
            state = read_json(runtime_path, {})
            state["supervisor_pid"] = os.getpid()
            atomic_json(runtime_path, state)
            result = run_loop(root, provider)
            if result.get("status") in TERMINAL:
                return result
        except Exception as error:
            append_jsonl(harness / "logs" / "supervisor.jsonl", {"ts": now(), "level": "error", "event": "restart", "detail": str(error)})
        time.sleep(5)
    return {"status": "stopped"}


def stop_loop(root: Path) -> dict[str, Any]:
    harness = require_harness(root)
    atomic_text(harness / "STOP", now() + "\n")
    return {"status": "stop-requested", "runtime": read_json(_runtime_path(harness), {})}


def patrol(root: Path, restart: bool, script: Path) -> dict[str, Any]:
    harness = require_harness(root)
    contract = _load_contract(harness)
    state = read_json(_runtime_path(harness), {})
    last_seen = state.get("last_seen")
    age_minutes = None
    if last_seen:
        from datetime import datetime, timezone
        age_minutes = (datetime.now(timezone.utc) - datetime.fromisoformat(last_seen)).total_seconds() / 60
    threshold = float(contract.get("watchdog", {}).get("stale_after_minutes", 120))
    stale = age_minutes is None or age_minutes > threshold
    restarted = None
    if restart and stale and state.get("status") not in TERMINAL:
        pid = state.get("supervisor_pid")
        if _pid_alive(pid):
            try:
                os.kill(int(pid), signal.SIGTERM)
            except OSError:
                pass
            for _ in range(20):
                if not _pid_alive(pid):
                    break
                time.sleep(0.1)
        state["status"] = "restarting"
        atomic_json(_runtime_path(harness), state)
        restarted = start_detached(root, state.get("provider"), script)
    append_jsonl(harness / "logs" / "heartbeat.jsonl", {"ts": now(), "source": "watchdog", "event": "patrol", "stale": stale, "restarted": restarted})
    task_id = state.get("task_id")
    if task_id and task_paths(harness, task_id)["task"].exists():
        task_log(root, task_id, "heartbeat", "watchdog", "warn" if stale else "info", "patrol",
                 {"stale": stale, "age_minutes": age_minutes, "restarted": restarted})
    return {"stale": stale, "age_minutes": age_minutes, "threshold_minutes": threshold, "restarted": restarted}
