from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from common import append_jsonl, atomic_json, atomic_text, now, read_json, require_harness
from runtime import TERMINAL, _pid_alive, run_loop
from state import task_log, task_paths


def _runtime_path(harness: Path) -> Path:
    return harness / "state" / "loop-runtime.json"


def _acquire_start_guard(harness: Path) -> Path:
    lock = harness / "state" / "supervisor-start.lock"
    for _ in range(100):
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            return lock
        except FileExistsError:
            time.sleep(0.05)
    raise RuntimeError("supervisor start is busy")


def start_detached(root: Path, provider: str | None, script: Path) -> dict[str, Any]:
    harness = require_harness(root)
    guard = _acquire_start_guard(harness)
    try:
        stop = harness / "STOP"
        if stop.exists():
            stop.unlink()
        runtime = read_json(_runtime_path(harness), {})
        if runtime.get("status") in ("starting", "running", "idle") and _pid_alive(runtime.get("supervisor_pid")):
            return {"status": "already-running", "pid": runtime["supervisor_pid"]}
        log = (harness / "logs" / "supervisor.log").open("a", encoding="utf-8")
        command = [sys.executable, str(script), "supervise", "--root", str(root)]
        if provider:
            command += ["--provider", provider]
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
    finally:
        if guard.exists():
            guard.unlink()


def supervise(root: Path, provider: str | None = None) -> dict[str, Any]:
    harness = require_harness(root)
    runtime_path = _runtime_path(harness)
    while not (harness / "STOP").exists():
        try:
            state = read_json(runtime_path, {})
            state["supervisor_pid"] = os.getpid()
            atomic_json(runtime_path, state)
            result = run_loop(root, provider)
            if result.get("status") == "idle":
                time.sleep(2)
                continue
            if result.get("status") in TERMINAL:
                continue
        except Exception as error:
            append_jsonl(harness / "logs" / "supervisor.jsonl", {
                "ts": now(), "level": "error", "event": "restart", "detail": str(error)
            })
        time.sleep(5)
    return {"status": "stopped"}


def stop_loop(root: Path) -> dict[str, Any]:
    harness = require_harness(root)
    atomic_text(harness / "STOP", now() + "\n")
    return {"status": "stop-requested", "runtime": read_json(_runtime_path(harness), {})}


def patrol(root: Path, restart: bool, script: Path) -> dict[str, Any]:
    harness = require_harness(root)
    contract = read_json(harness / "loop.json", {})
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
    append_jsonl(harness / "logs" / "heartbeat.jsonl", {
        "ts": now(), "source": "watchdog", "event": "patrol", "stale": stale, "restarted": restarted
    })
    task_id = state.get("task_id")
    if task_id and task_paths(harness, task_id)["task"].exists():
        task_log(root, task_id, "heartbeat", "watchdog", "warn" if stale else "info", "patrol", {
            "stale": stale, "age_minutes": age_minutes, "restarted": restarted
        })
    return {"stale": stale, "age_minutes": age_minutes, "threshold_minutes": threshold, "restarted": restarted}
