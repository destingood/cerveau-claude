"""The judge's steps of the Claude Code bench in the audit journal (ADR-074, B366). Stdlib only.

The hook ``.claude/hooks/guard_verdicts.py`` journals, through this module:

- ``lecture``: the judge subagent (``agent_id``) opened its judge file ``juge/<label>.md``. One
  label per judge, one judge per label: the binding says which verdict that judge may write;
- ``verdict``: the digest of the verdict that judge wrote, once its Write is done.

Scoring (``core/evals/claude_code_score.py``) counts a verdict only when exactly one ``verdict``
entry of the judge (``agent_id`` set, ``agent_type`` ``juge-evals``, bound to that label) holds its
digest. This holds against writes through Claude Code's tools, which the hook sees; code that the
session runs (a script) can append entries with the same fields: only the judge launched by code
(B367) would close that.

Stdlib and ``core.audit.chain`` only: the Claude Code hooks import this module with whatever
Python runs them, before the project virtualenv exists.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

from core.audit.chain import AuditJournal

BENCH_DIR = Path("var") / "evals" / "claude-code"
VERDICTS_DIR = "verdicts"
STATUS = "evals_claude_code"  # never campagne_eval nor rapport_eval: no promotion (ADR-074)
PREPARED_STEP = "juge"  # `cerveau evals preparer-juge`: the judge files and their table
READING_STEP = "lecture"
VERDICT_STEP = "verdict"
JUDGE_AGENT_NAME = "juge-evals"  # the subagent's `name` (.claude/agents/juge-evals.md)
RUN_ID = re.compile(r"^[0-9]{8}T[0-9]{6}-[0-9a-f]{6}$")
VERDICT_FILE = re.compile(r"^(j[0-9]{2,})\.json$")  # the anonymous labels of `labels()`
_PREFIX = "evals-cc-"


def sha256(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def request_id(run: str) -> str:
    """The request of every journal entry of a run."""
    return f"{_PREFIX}{run}"


def bench_payloads(journal: AuditJournal, run: str | None = None) -> Iterator[dict[str, Any]]:
    """The bench's payloads in journal order: every run's, or only ``run``'s."""
    if not journal.path.exists():
        return
    for line in journal.path.read_text(encoding="utf-8").splitlines():
        entry = json.loads(line)
        given = str(entry.get("request_id") or "")
        wanted = given == request_id(run) if run else given.startswith(_PREFIX)
        if not wanted or entry.get("payload_ref") is None:
            continue
        payload = journal.read_payload(entry["payload_ref"])
        if isinstance(payload, dict) and payload.get("status") == STATUS:
            yield payload


def latest_prepared(journal: AuditJournal) -> dict[str, Any] | None:
    """The payload of the last run whose judge files were prepared, or None."""
    found = None
    for payload in bench_payloads(journal):
        if payload.get("etape") == PREPARED_STEP:
            found = payload
    return found


def _append(
    journal: AuditJournal,
    run: str,
    step: str,
    versions: Mapping[str, str] | None,
    **payload: str,
) -> None:
    journal.append(
        actor="interface",
        event="DECISION",
        request_id=request_id(run),
        versions=versions,
        payload={"status": STATUS, "etape": step, "run": run, **payload},
    )


def from_judge(payload: Mapping[str, Any]) -> bool:
    """Whether a payload names the judge subagent as its author (fields the hook writes)."""
    return bool(str(payload.get("agent_id") or "").strip()) and (
        payload.get("agent_type") == JUDGE_AGENT_NAME
    )


def journal_reading(
    journal: AuditJournal,
    run: str,
    label: str,
    *,
    versions: Mapping[str, str] | None = None,
    origin: Mapping[str, str] | None = None,
) -> None:
    """The judge ``origin['agent_id']`` opened the judge file of ``label``: its one label."""
    _append(journal, run, READING_STEP, versions, etiquette=label, **(origin or {}))


def readings(journal: AuditJournal, run: str) -> list[tuple[str, str]]:
    """(label, agent_id) of each judge's reading of the run, in order."""
    return [
        (str(payload["etiquette"]), str(payload["agent_id"]))
        for payload in bench_payloads(journal, run)
        if payload.get("etape") == READING_STEP and from_judge(payload)
    ]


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
    _append(journal, run, VERDICT_STEP, versions, etiquette=label, verdict=digest, **(origin or {}))
    return digest


def verdict_entries(journal: AuditJournal, run: str) -> list[dict[str, Any]]:
    """The payloads of the run's verdicts that name the judge as their author."""
    return [
        payload
        for payload in bench_payloads(journal, run)
        if payload.get("etape") == VERDICT_STEP and from_judge(payload)
    ]


def journaled_verdicts(journal: AuditJournal, run: str) -> dict[str, list[str]]:
    """The digests journaled for each verdict of the run, in the order they were written.

    Only an entry of the judge subagent counts, and only for the label that judge opened: an
    entry without the judge's ``agent_id`` and ``agent_type``, or of a judge bound to another
    label, is ignored (B366).
    """
    bound = set(readings(journal, run))
    found: dict[str, list[str]] = {}
    for payload in verdict_entries(journal, run):
        label = str(payload["etiquette"])
        if (label, str(payload["agent_id"])) in bound:
            found.setdefault(label, []).append(str(payload["verdict"]))
    return found
