from __future__ import annotations

from pathlib import Path
from typing import Any

from common import append_jsonl, atomic_text, now
from provider import Result, adapter_id, available
from state import task_log, task_paths, update_progress


def sync_task(root: Path, task_id: str, state: dict[str, Any], status: str | None = None) -> None:
    update_progress(
        root, task_id, status=status or state["status"], provider=state["provider"],
        adapter=adapter_id(state["provider"]) if state["provider"] != "command" else "command",
        iteration=state["iteration"], total_findings=state.get("total_findings", 0),
        stale_count=state["stale_count"], attention_required=state["attention_required"],
        acceptance_score=state.get("last_acceptance", {}).get("score", 0),
        last_worker_returncode=state.get("last_worker_returncode"),
    )


def record_iteration(root: Path, harness: Path, task_id: str, state: dict[str, Any],
                     worker: Result, acceptance: dict[str, Any]) -> None:
    paths = task_paths(harness, task_id)
    provider_name = state["provider"]
    adapter = adapter_id(provider_name) if provider_name != "command" else "command"
    raw = paths["logs"] / "providers" / adapter / f"iteration-{state['iteration']}.log"
    atomic_text(raw, worker.stdout + ("\n[stderr]\n" + worker.stderr if worker.stderr else ""))
    detail = {
        "returncode": worker.returncode, "acceptance": acceptance,
        "raw_log": str(raw.relative_to(root)).replace("\\", "/"),
    }
    task_log(root, task_id, "work", "worker", "info" if worker.returncode == 0 else "error",
             "iteration", detail, provider=provider_name, adapter=adapter, iteration=state["iteration"])
    summary = {
        "ts": now(), "iteration": state["iteration"], "provider": provider_name,
        "adapter": adapter, "worker_returncode": worker.returncode,
        "acceptance_score": acceptance["score"], "accepted": acceptance["passed"],
    }
    append_jsonl(paths["state"] / "iteration_log.jsonl", summary)
    finding = {
        **summary, "source": "worker", "level": "info", "event": "iteration-result",
        "detail": (worker.stdout + worker.stderr)[-4000:],
    }
    append_jsonl(paths["state"] / "findings.jsonl", finding)
    state["total_findings"] = state.get("total_findings", 0) + 1
    task_log(root, task_id, "orchestrator", "orchestrator", "info", "acceptance", acceptance,
             provider=provider_name, adapter=adapter, iteration=state["iteration"])


def fallback_provider(state: dict[str, Any], contract: dict[str, Any]) -> str | None:
    if not contract.get("provider_fallback", True) or state["provider"] == "command":
        return None
    failed = set(state.get("failed_providers", [])) | {state["provider"]}
    for candidate in ("codex", "claude"):
        if candidate not in failed and available(candidate):
            state["failed_providers"] = sorted(failed)
            return candidate
    return None
