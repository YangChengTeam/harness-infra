from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class Result:
    returncode: int
    stdout: str
    stderr: str


def adapter_specs() -> dict[str, dict[str, Any]]:
    return {
        "claude-code": {
            "schema_version": 1, "id": "claude-code", "provider": "claude",
            "project_guidance": "CLAUDE.md", "skill_invocation": "harness-infra",
            "fresh_session": True, "state_transport": "task-files",
            "command_template": [
                "claude", "-p", "--permission-mode", "auto",
                "--no-session-persistence", "--output-format", "text", "{prompt}",
            ],
            "notes": "Do not add --bare: it skips plugin and skill discovery.",
        },
        "codex": {
            "schema_version": 1, "id": "codex", "provider": "codex",
            "project_guidance": "AGENTS.md", "skill_invocation": "$harness-infra",
            "fresh_session": True, "state_transport": "task-files",
            "command_template": [
                "codex", "exec", "--ephemeral", "--skip-git-repo-check",
                "--sandbox", "workspace-write", "-C", "{root}", "{prompt}",
            ],
        },
    }


def adapter_id(provider: str) -> str:
    return "claude-code" if provider == "claude" else provider


def available(provider: str) -> bool:
    return bool(shutil.which(provider))


def _prefix(name: str) -> list[str]:
    resolved = shutil.which(name)
    if not resolved:
        raise RuntimeError(f"Provider CLI is unavailable: {name}")
    suffix = Path(resolved).suffix.lower()
    if suffix in (".cmd", ".bat"):
        return [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", resolved]
    if suffix == ".ps1":
        return ["powershell", "-NoProfile", "-File", resolved]
    return [resolved]


def select(requested: str) -> str:
    if requested != "auto":
        _prefix(requested)
        return requested
    for candidate in ("codex", "claude"):
        if shutil.which(candidate):
            return candidate
    raise RuntimeError("Neither codex nor claude CLI is available")


def run_agent(provider: str, root: Path, prompt: str, timeout_seconds: int) -> Result:
    if provider == "codex":
        command = _prefix("codex") + [
            "exec", "--ephemeral", "--skip-git-repo-check", "--sandbox", "workspace-write",
            "-C", str(root), prompt
        ]
    elif provider == "claude":
        command = _prefix("claude") + [
            "-p", "--permission-mode", "auto", "--no-session-persistence",
            "--output-format", "text", prompt
        ]
    else:
        raise RuntimeError(f"Unsupported provider: {provider}")
    try:
        result = subprocess.run(
            command, cwd=root, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout_seconds, check=False
        )
        return Result(result.returncode, result.stdout, result.stderr)
    except subprocess.TimeoutExpired as error:
        stdout = error.stdout.decode("utf-8", "replace") if isinstance(error.stdout, bytes) else (error.stdout or "")
        stderr = error.stderr.decode("utf-8", "replace") if isinstance(error.stderr, bytes) else (error.stderr or "")
        return Result(124, stdout, stderr + f"\nTimed out after {timeout_seconds}s")
