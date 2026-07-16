#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from bootstrap import initialize
from contract import configure
from doctor import diagnose
from evolution import observe, promote
from runtime import patrol, run_loop, start_detached, stop_loop, supervise
from state import create_task, event, set_status, status


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Repository harness bootstrap and state helper")
    commands = parser.add_subparsers(dest="command", required=True)

    init = commands.add_parser("init")
    init.add_argument("--root", default=".")
    init.add_argument("--refresh", action="store_true")

    new = commands.add_parser("new-task")
    new.add_argument("--root", default=".")
    new.add_argument("--goal", required=True)

    config = commands.add_parser("configure")
    config.add_argument("--root", default=".")
    config.add_argument("--objective", required=True)
    config.add_argument("--provider", choices=("auto", "codex", "claude"))
    config.add_argument("--accept", action="append", default=[])
    config.add_argument("--accept-file", action="append", default=[])
    config.add_argument("--worker-command")
    config.add_argument("--on-success", action="append")
    config.add_argument("--on-failure", action="append")
    config.add_argument("--on-stall", action="append")
    config.add_argument("--max-iterations", type=int)
    config.add_argument("--watchdog-stale-minutes", type=float)
    config.add_argument("--intent")
    config.add_argument("--milestone", action="append")
    config.add_argument("--validation", action="append")
    config.add_argument("--acceptance-note", action="append")
    config.add_argument("--constraint", action="append")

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
        return create_task(root, args.goal)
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
