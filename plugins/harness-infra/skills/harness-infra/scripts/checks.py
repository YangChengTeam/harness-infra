from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from provider import Result


def run_command(command: str, root: Path, timeout_seconds: int) -> Result:
    try:
        result = subprocess.run(
            command, cwd=root, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout_seconds, shell=True, check=False
        )
        return Result(result.returncode, result.stdout, result.stderr)
    except subprocess.TimeoutExpired as error:
        stdout = error.stdout.decode("utf-8", "replace") if isinstance(error.stdout, bytes) else (error.stdout or "")
        stderr = error.stderr.decode("utf-8", "replace") if isinstance(error.stderr, bytes) else (error.stderr or "")
        return Result(124, stdout, stderr + f"\nTimed out after {timeout_seconds}s")


def evaluate(checks: list[dict[str, Any]], root: Path, timeout_seconds: int) -> dict[str, Any]:
    results = []
    for index, check in enumerate(checks):
        kind = check.get("kind", "command")
        if kind == "command":
            result = run_command(str(check.get("command", "")), root, timeout_seconds)
            passed, output = result.returncode == 0, (result.stdout + result.stderr)[-8000:]
        elif kind == "file_exists":
            target = root / str(check.get("path", ""))
            passed, output = target.exists(), str(target)
        else:
            passed, output = False, f"Unsupported acceptance kind: {kind}"
        results.append({
            "id": str(check.get("id", f"check-{index + 1}")), "kind": kind,
            "required": bool(check.get("required", True)), "passed": passed, "output": output
        })
    required = [item for item in results if item["required"]]
    return {
        "passed": bool(required) and all(item["passed"] for item in required),
        "score": sum(1 for item in required if item["passed"]),
        "required": len(required), "results": results
    }


def automate(commands: list[str], root: Path, timeout_seconds: int) -> list[dict[str, Any]]:
    results = []
    for command in commands:
        result = run_command(command, root, timeout_seconds)
        results.append({
            "command": command, "returncode": result.returncode,
            "output": (result.stdout + result.stderr)[-8000:]
        })
        if result.returncode != 0:
            break
    return results
