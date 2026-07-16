#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from bootstrap import initialize
from common import read_json, require_harness
from contract import compile_contract, configure
from doctor import diagnose
from evolution import observe, promote
from runtime import run_loop
from state import create_task, event, set_status, status
from supervisor_runtime import patrol, start_detached, stop_loop, supervise


def add_contract_arguments(command: argparse.ArgumentParser) -> None:
    command.add_argument("--root", default=".")
    command.add_argument("--objective", required=True)
    command.add_argument("--provider", choices=("auto", "codex", "claude"))
    command.add_argument("--accept", action="append", default=[])
    command.add_argument("--accept-file", action="append", default=[])
    command.add_argument("--worker-command")
    command.add_argument("--on-success", action="append")
    command.add_argument("--on-failure", action="append")
    command.add_argument("--on-stall", action="append")
    command.add_argument("--max-iterations", type=int)
    command.add_argument("--watchdog-stale-minutes", type=float)
    command.add_argument("--intent")
    command.add_argument("--milestone", action="append")
    command.add_argument("--validation", action="append")
    command.add_argument("--acceptance-note", action="append")
    command.add_argument("--constraint", action="append")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Repository harness bootstrap and state helper")
    commands = parser.add_subparsers(dest="command", required=True)

    init = commands.add_parser("init")
    init.add_argument("--root", default=".")
    init.add_argument("--refresh", action="store_true")

    new = commands.add_parser("new-task")
    new.add_argument("--root", default=".")
    new.add_argument("--goal")
    new.add_argument("--provider", choices=("auto", "codex", "claude"))
    new.add_argument("--no-start", action="store_true")

    add_contract_arguments(commands.add_parser("configure"))
    add_contract_arguments(commands.add_parser("submit"))

    start = commands.add_parser("start")
    start.add_argument("--root", default=".")
    start.add_argument("--provider", choices=("codex", "claude"))

    loop = commands.add_parser("loop")
    loop.add_argument("--root", default=".")
    loop.add_argument("--provider", choices=("codex", "claude"))
    loop.add_argument("--once", action="store_true")

    supervisor = commands.add_parser("supervise")
    supervisor.add_argument("--root", default=".")
    supervisor.add_argument("--provider", choices=("codex", "claude"))

    stop = commands.add_parser("stop")
    stop.add_argument("--root", default=".")

    watchdog = commands.add_parser("watchdog")
    watchdog.add_argument("--root", default=".")
    watchdog.add_argument("--restart", action="store_true")

    log = commands.add_parser("event")
    log.add_argument("--root", default=".")
    log.add_argument("--task", required=True)
    log.add_argument("--level", choices=("info", "warn", "error", "decision"), default="info")
    log.add_argument("--name", required=True)
    log.add_argument("--detail", required=True)

    update = commands.add_parser("set-status")
    update.add_argument("--root", default=".")
    update.add_argument("--task", required=True)
    update.add_argument("--status", choices=("ready", "running", "failed", "completed", "blocked"), required=True)
    update.add_argument("--stage")

    show = commands.add_parser("status")
    show.add_argument("--root", default=".")
    show.add_argument("--task")

    obs = commands.add_parser("observe")
    obs.add_argument("--root", default=".")
    obs.add_argument("--symptom", required=True)
    obs.add_argument("--rule", required=True)
    obs.add_argument("--evidence", required=True)
    obs.add_argument("--verification", required=True)

    evolve = commands.add_parser("evolve")
    evolve.add_argument("--root", default=".")
    evolve.add_argument("--threshold", type=int, default=3)

    doctor = commands.add_parser("doctor")
    doctor.add_argument("--root", default=".")
    return parser


def execute(args: argparse.Namespace) -> Any:
    root = Path(args.root).expanduser().resolve()
    if args.command == "init":
        return initialize(root, args.refresh)
    if args.command == "new-task":
        harness = require_harness(root)
        contract = read_json(harness / "loop.json", {})
        if args.goal:
            contract["objective"] = args.goal
            contract.setdefault("design", {})["intent"] = args.goal
        if args.provider:
            contract["provider"] = args.provider
        if not str(contract.get("objective", "")).strip():
            raise ValueError("new task requires a compiled objective")
        if not contract.get("acceptance"):
            raise ValueError("new task requires at least one acceptance check")
        task = create_task(root, contract, contract.get("provider", "auto"))
        supervisor = None if args.no_start else start_detached(root, args.provider, Path(__file__).resolve())
        return {"task": task, "task_path": str(harness / "tasks" / task["task_id"]), "supervisor": supervisor}
    if args.command == "submit":
        harness = require_harness(root)
        contract = compile_contract(
            read_json(harness / "loop.json", {}), args.objective, args.provider,
            args.accept, args.accept_file, args.worker_command, args.on_success,
            args.on_failure, args.on_stall, args.max_iterations,
            args.watchdog_stale_minutes, args.intent, args.milestone,
            args.validation, args.acceptance_note, args.constraint,
        )
        if not contract.get("acceptance"):
            raise ValueError("new task requires at least one acceptance check")
        task = create_task(root, contract, contract.get("provider", "auto"))
        supervisor = start_detached(root, args.provider, Path(__file__).resolve())
        return {"task": task, "task_path": str(harness / "tasks" / task["task_id"]), "supervisor": supervisor}
    if args.command == "configure":
        return configure(
            root, args.objective, args.provider, args.accept, args.accept_file,
            args.worker_command, args.on_success, args.on_failure, args.on_stall,
            args.max_iterations, args.watchdog_stale_minutes, args.intent,
            args.milestone, args.validation, args.acceptance_note, args.constraint
        )
    if args.command == "start":
        return start_detached(root, args.provider, Path(__file__).resolve())
    if args.command == "loop":
        return run_loop(root, args.provider, args.once)
    if args.command == "supervise":
        return supervise(root, args.provider)
    if args.command == "stop":
        return stop_loop(root)
    if args.command == "watchdog":
        return patrol(root, args.restart, Path(__file__).resolve())
    if args.command == "event":
        return event(root, args.task, args.level, args.name, args.detail)
    if args.command == "set-status":
        return set_status(root, args.task, args.status, args.stage)
    if args.command == "status":
        return status(root, args.task)
    if args.command == "observe":
        return observe(root, args.symptom, args.rule, args.evidence, args.verification)
    if args.command == "evolve":
        if args.threshold < 2:
            raise ValueError("threshold must be at least 2")
        return promote(root, args.threshold)
    if args.command == "doctor":
        return diagnose(root)
    raise ValueError(args.command)


def main(argv: list[str] | None = None) -> int:
    try:
        result = execute(build_parser().parse_args(argv))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (FileNotFoundError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
