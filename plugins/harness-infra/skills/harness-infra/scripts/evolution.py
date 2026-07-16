from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from common import append_jsonl, atomic_text, now, require_harness


def _fingerprint(symptom: str, rule: str) -> str:
    normalized = re.sub(r"\s+", " ", f"{symptom}::{rule}".strip().lower())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def observe(root: Path, symptom: str, rule: str, evidence: str, verification: str) -> dict[str, Any]:
    harness = require_harness(root)
    record = {
        "ts": now(), "fingerprint": _fingerprint(symptom, rule), "symptom": symptom,
        "candidate_rule": rule, "evidence": evidence, "verification": verification
    }
    append_jsonl(harness / "memory" / "observations.jsonl", record)
    return record


def promote(root: Path, threshold: int = 3) -> dict[str, Any]:
    harness = require_harness(root)
    observations = harness / "memory" / "observations.jsonl"
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    if observations.exists():
        for line in observations.read_text(encoding="utf-8").splitlines():
            if line.strip():
                item = json.loads(line)
                groups[item["fingerprint"]].append(item)
    promoted = []
    for fingerprint, items in sorted(groups.items()):
        verified = [item for item in items if str(item.get("verification", "")).strip()]
        if len(items) >= threshold and len(verified) >= threshold:
            promoted.append({"fingerprint": fingerprint, "count": len(items), "rule": items[-1]["candidate_rule"]})
    lines = ["# Promoted harness rules", "", "Apply these rules with human-authored project guidance.", ""]
    lines.extend(f"- [{item['fingerprint']}] {item['rule']} (verified observations: {item['count']})" for item in promoted)
    if not promoted:
        lines.append("No rule has met the evidence threshold.")
    atomic_text(harness / "memory" / "rules.md", "\n".join(lines) + "\n")
    return {"threshold": threshold, "observations": sum(map(len, groups.values())), "promoted": promoted}
