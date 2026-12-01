"""An intent sent once, even when a record of the sending is lost (B353, review m4), and every
refusal of the adapter journaled (m5).

Three records stop a second sending: the audit journal, the send register ``var/live/sent.jsonl``
kept apart from it, and the broker's own record of the day (``known_intents``, read by the gate).
Each test removes one or two of them and the retry is still refused.
"""

from __future__ import annotations

import contextlib
import json
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from core.approvals.store import ApprovalStore, Trail
from core.audit.chain import AuditJournal
from core.execution import live as live_module
from core.execution.intent import OrderIntent
from core.execution.live import (
    GUARD_REQUEST,
    LIVE_SENT,
    SUBMIT_ACTOR,
    LiveDisabled,
    LiveGateRefused,
    LiveNotSent,
    read_sent,
)
from core.risk_gate.live import LiveBook, fingerprint
from tests.execution_cases import MemoryJournal, make_intent
from tests.risk_gate.test_live_gate import book_data
from tests.test_execution_live import RULES, Client, granted, project
from tests.test_execution_live_gate import LIVE, NOW
from tests.test_execution_live_submission import adapter, guard_entries


@pytest.fixture
def approvals() -> Iterator[ApprovalStore]:
    with ApprovalStore.memory(RULES, Trail(MemoryJournal(), "live-register-test")) as store:
        yield store


@pytest.fixture
def restored() -> Iterator[ApprovalStore]:
    """A second approval store, as one restored from a backup: it approves the intent again."""
    with ApprovalStore.memory(RULES, Trail(MemoryJournal(), "live-register-restored")) as store:
        yield store


def sent_once(tmp_path: Path, approvals: ApprovalStore) -> tuple[Path, Path, Client]:
    """make_intent(0) sent once, on a real journal under ``tmp_path``: the project's root and
    the journal's path."""
    intent = make_intent(0)
    granted(approvals, intent)
    root, path, client = (
        project(tmp_path, live=LIVE),
        tmp_path / "audit" / "journal.jsonl",
        Client(),
    )
    assert adapter(root, approvals, client, AuditJournal(path)).submit(intent, now=NOW).accepted
    return root, path, client


def retry(root: Path, path: Path, store: ApprovalStore, client: Client, **options: Any) -> None:
    intent = make_intent(0)
    granted(store, intent)
    adapter(root, store, client, AuditJournal(path), **options).submit(intent, now=NOW)


# The journal moved, truncated or replaced: the register refuses ---------------------------


def test_a_journal_moved_away_does_not_open_a_second_sending(
    tmp_path: Path, approvals: ApprovalStore, restored: ApprovalStore
) -> None:
    """The auditor's case: the journal moved, as an older backup put back would leave it."""
    root, path, client = sent_once(tmp_path, approvals)
    path.rename(path.with_suffix(".old"))
    with pytest.raises(LiveNotSent, match="déjà envoyée au courtier"):
        retry(root, path, restored, client)
    assert client.calls == ["submit"]


def test_a_truncated_journal_does_not_open_a_second_sending(
    tmp_path: Path, approvals: ApprovalStore, restored: ApprovalStore
) -> None:
    root, path, client = sent_once(tmp_path, approvals)
    lines = path.read_bytes().splitlines(keepends=True)
    path.write_bytes(b"".join(lines[:1]))  # only the gate's acceptance is left
    assert not AuditJournal(path).payloads(actor=SUBMIT_ACTOR, event="ORDER_STATE")
    with pytest.raises(LiveNotSent, match="déjà envoyée au courtier"):
        retry(root, path, restored, client)
    assert client.calls == ["submit"]


def test_a_journal_replaced_by_an_empty_one_does_not_open_a_second_sending(
    tmp_path: Path, approvals: ApprovalStore, restored: ApprovalStore
) -> None:
    root, path, client = sent_once(tmp_path, approvals)
    path.write_bytes(b"")
    with pytest.raises(LiveNotSent, match="déjà envoyée au courtier"):
        retry(root, path, restored, client)
    assert client.calls == ["submit"]


# The register lost: the journal refuses; both lost: the broker's record refuses -----------


def test_a_register_lost_leaves_the_journal_to_refuse(
    tmp_path: Path, approvals: ApprovalStore, restored: ApprovalStore
) -> None:
    root, path, client = sent_once(tmp_path, approvals)
    (root / LIVE_SENT).unlink()
    with pytest.raises(LiveNotSent, match="déjà envoyée au courtier"):
        retry(root, path, restored, client)
    assert client.calls == ["submit"]


def test_both_records_lost_leave_the_broker_s_record_to_refuse(
    tmp_path: Path, approvals: ApprovalStore, restored: ApprovalStore
) -> None:
    """The whole of ``var`` put back from a backup: the broker still shows the day's order,
    and an intent goes out only on its own day."""
    root, path, client = sent_once(tmp_path, approvals)
    path.rename(path.with_suffix(".old"))
    (root / LIVE_SENT).unlink()
    shown = LiveBook.model_validate(
        book_data(known_intents=frozenset({fingerprint(make_intent(0))}))
    )
    with pytest.raises(LiveGateRefused) as caught:
        retry(root, path, restored, client, book=lambda *_: shown)
    assert caught.value.reasons == ("idempotence : déjà chez le courtier : jamais deux fois",)
    assert client.calls == ["submit"]


# The register itself ----------------------------------------------------------------------


def test_the_register_is_written_before_the_broker_is_called(
    tmp_path: Path, approvals: ApprovalStore
) -> None:
    intent = make_intent(0)
    granted(approvals, intent)
    root = project(tmp_path, live=LIVE)
    seen: list[frozenset[str]] = []

    class Watching(Client):
        def submit(self, given: OrderIntent, *, now: datetime) -> Any:
            seen.append(read_sent(root / LIVE_SENT))
            return super().submit(given, now=now)

    adapter(root, approvals, Watching(), MemoryJournal()).submit(intent, now=NOW)
    assert seen == [frozenset({fingerprint(intent), str(intent.intent_id)})]
    (line,) = (root / LIVE_SENT).read_text(encoding="utf-8").splitlines()
    assert set(json.loads(line)) == {"intent_sha256", "intent_id", "at"}  # nothing of the account


def test_an_absent_register_reads_as_empty(tmp_path: Path) -> None:
    assert read_sent(tmp_path / "absent.jsonl") == frozenset()


@pytest.mark.parametrize(
    "content", [b"pas du json\n", b'{"intent_id": "x"}\n', b"[]\n"], ids=["text", "partial", "list"]
)
def test_an_unreadable_register_refuses(
    tmp_path: Path, approvals: ApprovalStore, content: bytes
) -> None:
    intent = make_intent(0)
    granted(approvals, intent)
    root = project(tmp_path, live=LIVE)
    (root / LIVE_SENT).parent.mkdir(parents=True, exist_ok=True)
    (root / LIVE_SENT).write_bytes(content)
    journal, client = MemoryJournal(), Client()
    with pytest.raises(LiveNotSent, match="registre des envois illisible"):
        adapter(root, approvals, client, journal).submit(intent, now=NOW)
    assert client.calls == []
    assert guard_entries(journal)[-1]["payload"]["refusals"] == [
        {"name": "idempotence", "code": "registre_illisible"}
    ]


def test_a_register_that_cannot_be_written_refuses(
    tmp_path: Path, approvals: ApprovalStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(*_args: Any) -> None:
        raise OSError("disque plein")

    monkeypatch.setattr(live_module, "append_sent", full)
    intent = make_intent(0)
    granted(approvals, intent)
    journal, client = MemoryJournal(), Client()
    with pytest.raises(LiveNotSent, match=r"envoi non enregistré \(OSError\)"):
        adapter(project(tmp_path, live=LIVE), approvals, client, journal).submit(intent, now=NOW)
    assert client.calls == []
    assert not [e for e in journal.entries if e["actor"] == SUBMIT_ACTOR]  # no "envoi" either
    assert guard_entries(journal)[-1]["payload"]["refusals"] == [
        {"name": "idempotence", "code": "registre_non_ecrit"}
    ]


# Every refusal of the adapter journaled (m5) -----------------------------------------------


def test_an_object_that_is_no_valid_intent_is_journaled(
    tmp_path: Path, approvals: ApprovalStore
) -> None:
    forged = make_intent(0).model_copy(update={"quantity": -500})
    journal, client = MemoryJournal(), Client()
    with pytest.raises(LiveGateRefused, match=r"intention invalide \(ValidationError\)") as caught:
        adapter(project(tmp_path, live=LIVE), approvals, client, journal).submit(forged, now=NOW)
    assert caught.value.__cause__ is not None
    (entry,) = journal.entries
    assert (entry["actor"], entry["request_id"]) == ("policy", f"{GUARD_REQUEST}intention-invalide")
    assert entry["payload"]["intent_id"] is None
    assert entry["payload"]["intent_sha256"] is None
    assert entry["payload"]["refusals"] == [{"name": "schema", "code": "intention_invalide"}]
    assert client.calls == []


def test_a_lock_that_cannot_be_taken_refuses_and_is_journaled(
    tmp_path: Path, approvals: ApprovalStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    @contextlib.contextmanager
    def busy(_path: Path) -> Iterator[None]:
        raise OSError("verrou tenu")
        yield  # pragma: no cover - never reached

    monkeypatch.setattr(live_module, "_exclusive_lock", busy)
    intent = make_intent(0)
    granted(approvals, intent)
    journal, client = MemoryJournal(), Client()
    with pytest.raises(
        LiveNotSent, match=r"verrou des envois live indisponible \(OSError\)"
    ) as caught:
        adapter(project(tmp_path, live=LIVE), approvals, client, journal).submit(intent, now=NOW)
    assert isinstance(caught.value, LiveDisabled)
    assert isinstance(caught.value.__cause__, OSError)
    (entry,) = journal.entries  # before the gate: nothing judged without the lock
    assert entry["payload"]["refusals"] == [{"name": "verrou", "code": "indisponible"}]
    assert entry["payload"]["intent_sha256"] == fingerprint(intent)
    assert client.calls == []
