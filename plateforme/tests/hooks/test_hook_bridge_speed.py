"""Speed of the B360 hooks on a large journal (review of B360, finding 7).

The hooks read only their own session's entries, found by the request_id prefix, without parsing
the other lines. On a journal of 30 000 entries of 50 sessions, each hook's own work (in-process,
Python start-up and imports aside: about 60 ms, ADR-076) stays well under the 150 ms budget.
"""

from __future__ import annotations

import io
import json
import statistics
import sys
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from core.audit import AuditJournal, keyed
from core.audit.chain import GENESIS_HASH, canonical_json, entry_hash
from core.audit.keyed import AuditKey, Digester
from core.verification import user_said as us
from tests.hooks.hookutil import load_hook

pytestmark = pytest.mark.hooks
record_prompt = load_hook("record_prompt")
guard_answer = load_hook("guard_answer")
guard_bridge = load_hook("guard_bridge")
KEY = AuditKey(bytes(range(32)))  # a test key (B362, conftest)
DIGESTER = Digester(KEY)
SESSION = "5e55a0e2-0000-4000-8000-0000000b360f"
ANSWER = "Tes 12 345 € du Livret A restent disponibles."
ENTRIES = 30_000
BUDGET_MS = 150


class HeldKey:
    def load(self) -> AuditKey:
        return KEY


def noise(path: Path, count: int) -> None:
    """``count`` chained entries of 50 other sessions, written at once (no fsync per line)."""
    lines = []
    prev = GENESIS_HASH
    prefixes = (us.MESSAGE_PREFIX, us.REQUEST_PREFIX, us.VERIFIED_PREFIX, us.ANSWER_PREFIX)
    for n in range(count):
        entry: dict[str, Any] = {
            "seq": n + 1,
            "ts": "2026-12-01T10:00:00.000+01:00",
            "prev_hash": prev,
            "request_id": f"{prefixes[n % 4]}autre-{n % 50}:{uuid.uuid4().hex[:16]}",
            "actor": "interface",
            "event": "DECISION",
            "versions": {},
            "payload_ref": None,
            "redactions": [],
        }
        entry["hash"] = prev = entry_hash(entry)
        lines.append(canonical_json(entry))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\n".join(lines) + b"\n")


def median_ms(action: Callable[[], object], rounds: int = 9) -> float:
    times = []
    for _ in range(rounds):
        start = time.perf_counter()
        action()
        times.append((time.perf_counter() - start) * 1000)
    return statistics.median(times)


@pytest.mark.parametrize("count", [3_000, ENTRIES])
def test_each_hook_stays_well_under_budget_on_a_large_journal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any, count: int
) -> None:
    path = tmp_path / "audit" / "journal.jsonl"
    noise(path, count)
    monkeypatch.setenv("CERVEAU_AUDIT_JOURNAL", str(path))
    monkeypatch.setattr(keyed, "default_store", HeldKey)
    journal = AuditJournal(path)
    keyed.record_enrolment(journal, KEY, rotated=False)
    for n in range(20):  # the session's own history
        us.record_prompt(journal, DIGESTER, SESSION, f"p{n}", "J'ai 12 345 € et 3 %.")
    handshake = us.Handshake("h", SESSION, "p1", "t", us.draft_digest(DIGESTER, ANSWER))
    us.record_verification(journal, DIGESTER, handshake, {}, ok=True, source="cerveau-plateforme")
    transcript = tmp_path / "transcript.jsonl"
    transcript.write_text(
        json.dumps({"type": "user", "message": {"content": "Combien ?"}})
        + "\n"
        + json.dumps(
            {"type": "assistant", "message": {"content": [{"type": "text", "text": ANSWER}]}}
        )
        + "\n",
        encoding="utf-8",
    )
    stop = {
        "session_id": SESSION,
        "prompt_id": "p1",
        "transcript_path": str(transcript),
        "last_assistant_message": ANSWER,
    }
    prompt = {"session_id": SESSION, "prompt_id": "p1", "prompt": "Et mes 12 345 € ?"}
    call = {
        "session_id": SESSION,
        "prompt_id": "p1",
        "tool_name": "mcp__cerveau-plateforme__verifier",
        "tool_input": {"brouillon": ANSWER},
        "tool_use_id": "t",
        "mcp_server": {"source": "project"},
    }

    def handshake_call() -> None:
        monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(call).encode())))
        guard_bridge.main()

    assert guard_answer.respond(stop) == {}
    timings = {
        "record_prompt": median_ms(lambda: record_prompt.respond(prompt)),
        "guard_answer": median_ms(lambda: guard_answer.respond(stop)),
        "guard_bridge": median_ms(handshake_call),
    }
    with capsys.disabled():
        print(f"\nB360 hooks, journal of {count} entries, median ms: {timings}")
    assert all(ms < BUDGET_MS / 2 for ms in timings.values()), timings
