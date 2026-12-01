"""The verdicts of the Claude Code bench in the audit journal (ADR-074, B366). Stdlib only.

The judge subagent (``.claude/agents/juge-evals.md``) writes ``verdicts/<label>.json``; the hook
``.claude/hooks/guard_verdicts.py`` refuses that write to anyone else and, once the judge's write
is done, journals the verdict's digest through ``journal_verdict``. Scoring
(``core/evals/claude_code_score.py``) refuses a verdict that was not journaled so, journaled more
than once or changed since: a verdict the session wrote or rewrote never counts.

Stdlib and ``core.audit.chain`` only: the Claude Code hooks import this module with whatever
Python runs them, before the project virtualenv exists.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from pathlib import Path

from core.audit.chain import AuditJournal

BENCH_DIR = Path("var") / "evals" / "claude-code"
VERDICTS_DIR = "verdicts"
STATUS = "evals_claude_code"  # never campagne_eval nor rapport_eval: no promotion (ADR-074)
VERDICT_STEP = "verdict"
JUDGE_AGENT_NAME = "juge-evals"  # the subagent's `name` (.claude/agents/juge-evals.md)
RUN_ID = re.compile(r"^[0-9]{8}T[0-9]{6}-[0-9a-f]{6}$")
VERDICT_FILE = re.compile(r"^(j[0-9]{2,})\.json$")  # the anonymous labels of `labels()`


def sha256(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def request_id(run: str) -> str:
    """The request of every journal entry of a run."""
    return f"evals-cc-{run}"


def journal_verdict(
    journal: AuditJournal,
    run: str,
    label: str,
    text: str,
    *,
    versions: Mapping[str, str] | None = None,
    origin: Mapping[str, str] | None = None,
) -> str:
    """One DECISION entry for a verdict just written: its digest, never its content (R6, R11)."""
    digest = sha256(text)
    journal.append(
        actor="interface",
        event="DECISION",
        request_id=request_id(run),
        versions=versions,
        payload={
            "status": STATUS,
            "etape": VERDICT_STEP,
            "run": run,
            "etiquette": label,
            "verdict": digest,
            **(origin or {}),
        },
    )
    return digest


def journaled_verdicts(journal: AuditJournal, run: str) -> dict[str, list[str]]:
    """The digests journaled for each verdict of the run, in the order they were written."""
    found: dict[str, list[str]] = {}
    if not journal.path.exists():
        return found
    for line in journal.path.read_text(encoding="utf-8").splitlines():
        entry = json.loads(line)
        if entry.get("request_id") != request_id(run) or entry.get("payload_ref") is None:
            continue
        payload = journal.read_payload(entry["payload_ref"])
        if payload.get("status") == STATUS and payload.get("etape") == VERDICT_STEP:
            found.setdefault(str(payload["etiquette"]), []).append(str(payload["verdict"]))
    return found
