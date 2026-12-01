"""After the live Risk Gate (B353): the seven conditions' refusals journaled, and an intent sent
to the broker once at most, even across a crash between its sending and the broker's answer.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from core.approvals.store import ApprovalState, ApprovalStore, Trail
from core.audit.chain import AuditJournal
from core.execution.broker import AckCode, BrokerAck
from core.execution.intent import OrderIntent
from core.execution.live import (
    GUARD_REQUEST,
    SUBMIT_ACTOR,
    SUBMIT_REQUEST,
    Condition,
    LiveAdapter,
    LiveDisabled,
    LiveGateRefused,
    LiveNotSent,
)
from core.risk_gate.live import LiveBook, fingerprint
from tests.execution_cases import MemoryJournal, make_intent
from tests.risk_gate.test_live_gate import book_data
from tests.test_execution_live import RULES, Client, granted, project
from tests.test_execution_live_gate import LIVE, NOW, all_hold, at, books, granted_later

ACCOUNT = ("courtier-de-test", "98765", "cash_eur", "holdings")  # nothing of the account


@pytest.fixture
def approvals() -> Iterator[ApprovalStore]:
    with ApprovalStore.memory(RULES, Trail(MemoryJournal(), "live-submission-test")) as store:
        yield store


@pytest.fixture
def restored() -> Iterator[ApprovalStore]:
    """A second approval store, as one restored from a backup would be: the store refuses a
    second request for an intent, so only another store can approve it again. The journal of
    sendings must stop the retry on its own."""
    with ApprovalStore.memory(RULES, Trail(MemoryJournal(), "live-restored-test")) as store:
        yield store


def adapter(
    root: Path,
    store: ApprovalStore,
    client: Any,
    journal: Any,
    *,
    check: Any = all_hold,
    book: Any = books,
) -> LiveAdapter:
    return LiveAdapter(
        client,
        store,
        check,
        root=root,
        journal=journal,
        book=book,
        call_timeout_s=5,
        kill_target_s=10,
        clock=at(NOW),
    )


def guard_entries(journal: MemoryJournal) -> list[dict[str, Any]]:
    return [e for e in journal.entries if e["actor"] == "policy" and e["event"] == "POLICY"]


def sent_entries(journal: MemoryJournal) -> list[dict[str, Any]]:
    return [e for e in journal.entries if e["actor"] == SUBMIT_ACTOR]


def failing_check(**reasons: str) -> Any:
    def check(_intent: OrderIntent, _now: datetime) -> dict[Condition, str | None]:
        return dict.fromkeys(Condition) | {Condition(k): v for k, v in reasons.items()}

    return check


# The seven conditions' refusals, journaled ------------------------------------------------


def test_a_refusal_of_the_conditions_leaves_one_policy_entry(
    tmp_path: Path, approvals: ApprovalStore
) -> None:
    intent = make_intent(0)
    approval_id = granted(approvals, intent)
    journal, client = MemoryJournal(), Client()
    check = failing_check(acl="accès non protégé : config/live.yaml", kill_switch="engagé")
    live = adapter(project(tmp_path, live=LIVE), approvals, client, journal, check=check)
    with pytest.raises(LiveDisabled) as caught:
        live.submit(intent, now=NOW)
    assert not isinstance(caught.value, LiveGateRefused)
    assert caught.value.conditions == (Condition.ACL, Condition.KILL_SWITCH)
    assert client.calls == []
    assert approvals.get(approval_id, now=NOW).state is ApprovalState.ACCORDEE
    (gate_entry, entry) = journal.entries
    assert (gate_entry["actor"], gate_entry["payload"]["result"]) == ("risk_gate", "ACCEPTE")
    assert (entry["actor"], entry["event"]) == ("policy", "POLICY")
    assert entry["request_id"] == f"{GUARD_REQUEST}{intent.intent_id}"
    payload = entry["payload"]
    assert payload == {
        "environment": "live",
        "decided_at": NOW.isoformat(),
        "intent_id": str(intent.intent_id),
        "intent_sha256": fingerprint(intent),
        "result": "REFUSE",
        "refusals": [
            {"name": "acl", "code": "fausse"},
            {"name": "kill_switch", "code": "fausse"},
        ],
    }
    text = json.dumps(journal.entries, ensure_ascii=False, default=str)
    assert "accès non protégé" not in text  # a reason code, never the reason's text
    for secret in ACCOUNT:
        assert secret not in text


def test_a_condition_left_unevaluated_is_journaled_as_such(
    tmp_path: Path, approvals: ApprovalStore
) -> None:
    intent = make_intent(0)
    granted(approvals, intent)
    journal = MemoryJournal()

    def partial(_intent: OrderIntent, _now: datetime) -> dict[Condition, None]:
        return dict.fromkeys(c for c in Condition if c is not Condition.SIGNATURE)

    live = adapter(project(tmp_path, live=LIVE), approvals, Client(), journal, check=partial)
    with pytest.raises(LiveDisabled):
        live.submit(intent, now=NOW)
    (entry,) = guard_entries(journal)
    assert entry["payload"]["refusals"] == [{"name": "signature_n3", "code": "non_evaluee"}]


def test_conditions_that_cannot_be_read_all_refuse(
    tmp_path: Path, approvals: ApprovalStore
) -> None:
    intent = make_intent(0)
    granted(approvals, intent)
    journal, client = MemoryJournal(), Client()

    def broken(_intent: OrderIntent, _now: datetime) -> dict[Condition, None]:
        raise OSError("disque 12345678 illisible")

    live = adapter(project(tmp_path, live=LIVE), approvals, client, journal, check=broken)
    with pytest.raises(LiveDisabled) as caught:
        live.submit(intent, now=NOW)
    assert set(caught.value.conditions) == set(Condition)
    assert {reason for _, reason in caught.value.failures} == {"conditions illisibles (OSError)"}
    (entry,) = guard_entries(journal)
    assert {r["code"] for r in entry["payload"]["refusals"]} == {"illisible"}
    assert "12345678" not in json.dumps(journal.entries, default=str)
    assert client.calls == []


class FailsOn(MemoryJournal):
    """A journal that refuses every entry of ``actor``, and only those."""

    def __init__(self, actor: str) -> None:
        super().__init__()
        self.actor = actor

    def append(self, **entry: Any) -> dict[str, Any]:
        if entry["actor"] == self.actor:
            raise OSError("journal indisponible")
        return super().append(**entry)


def test_a_journal_that_refuses_the_entry_still_refuses_the_order(
    tmp_path: Path, approvals: ApprovalStore
) -> None:
    intent = make_intent(0)
    granted(approvals, intent)
    client = Client()
    check = failing_check(signature_n3="N2")
    live = adapter(project(tmp_path, live=LIVE), approvals, client, FailsOn("policy"), check=check)
    with pytest.raises(LiveDisabled) as caught:
        live.submit(intent, now=NOW)
    assert caught.value.conditions == (Condition.SIGNATURE,)
    assert isinstance(caught.value.__cause__, OSError)
    assert client.calls == []


def test_a_request_gone_before_sending_is_journaled(
    approvals: ApprovalStore, tmp_path: Path
) -> None:
    intent = make_intent(0)
    journal, client = MemoryJournal(), Client()
    live = adapter(project(tmp_path, live=LIVE), approvals, client, journal)
    with pytest.raises(LiveDisabled) as caught:  # all hold, but no request was ever made
        live.submit(intent, now=NOW)
    assert caught.value.failures == ((Condition.APPROBATION, "demande disparue avant l'envoi"),)
    (entry,) = guard_entries(journal)
    assert entry["payload"]["refusals"] == [{"name": "approbation", "code": "demande_disparue"}]
    assert client.calls == []


def test_an_approval_that_cannot_be_spent_is_journaled(
    tmp_path: Path, approvals: ApprovalStore
) -> None:
    intent = make_intent(0)
    granted(approvals, intent, sha="c" * 64)  # granted for another content: consume refuses
    journal, client = MemoryJournal(), Client()
    live = adapter(project(tmp_path, live=LIVE), approvals, client, journal)
    with pytest.raises(LiveDisabled) as caught:
        live.submit(intent, now=NOW)
    assert caught.value.conditions == (Condition.APPROBATION,)
    assert caught.value.__cause__ is not None
    (entry,) = guard_entries(journal)
    assert entry["payload"]["refusals"] == [
        {"name": "approbation", "code": "approbation_non_consommee"}
    ]
    assert client.calls == []


def test_an_order_the_conditions_refused_still_counts_for_the_gate(
    tmp_path: Path, approvals: ApprovalStore
) -> None:
    """The conservative side: the gate accepted it, so it counts among the orders of the day
    and spends its cash, even though the conditions then refused it (ADR-075)."""
    first, second = make_intent(0), make_intent(1)
    granted(approvals, first)
    granted_later(approvals, second)
    poor = LiveBook.model_validate(book_data(cash_eur=Decimal("1500")))
    journal = AuditJournal(tmp_path / "journal" / "journal.jsonl")
    root = project(tmp_path, live=LIVE)
    refusing = adapter(
        root, approvals, Client(), journal, check=failing_check(acl="non"), book=lambda *_: poor
    )
    with pytest.raises(LiveDisabled):
        refusing.submit(first, now=NOW)
    client = Client()
    with pytest.raises(LiveGateRefused) as caught:
        adapter(root, approvals, client, journal, book=lambda *_: poor).submit(second, now=NOW)
    assert "max_orders_per_day : trop d'ordres aujourd'hui" in caught.value.reasons
    assert client.calls == []


# An intent sent to the broker once at most ------------------------------------------------


def test_a_sending_is_journaled_before_the_call_and_its_answer_after(
    tmp_path: Path, approvals: ApprovalStore
) -> None:
    intent = make_intent(0)
    granted(approvals, intent)
    journal = MemoryJournal()
    seen: list[list[str]] = []

    class Watching(Client):
        def submit(self, given: OrderIntent, *, now: datetime) -> BrokerAck:
            seen.append([e["payload"]["step"] for e in sent_entries(journal)])
            super().submit(given, now=now)
            return BrokerAck(
                given.intent_id, True, "texte du courtier 12345678", code=AckCode.ACCEPTE
            )

    ack = adapter(project(tmp_path, live=LIVE), approvals, Watching(), journal).submit(
        intent, now=NOW
    )
    assert ack.accepted
    assert seen == [["envoi"]]  # written before the broker was called
    sent, answer = sent_entries(journal)
    assert (sent["event"], sent["request_id"]) == (
        "ORDER_STATE",
        f"{SUBMIT_REQUEST}{intent.intent_id}",
    )
    base = {
        "environment": "live",
        "intent_id": str(intent.intent_id),
        "intent_sha256": fingerprint(intent),
    }
    assert sent["payload"] == base | {"step": "envoi"}
    assert answer["payload"] == base | {
        "step": "reponse",
        "accepted": True,
        "code": "accepte",
        "duplicate": False,
    }
    assert "12345678" not in json.dumps(journal.entries, default=str)  # never the broker's text


def test_an_intent_is_never_sent_twice(
    tmp_path: Path, approvals: ApprovalStore, restored: ApprovalStore
) -> None:
    """Even with a second approval for it: the journal knows it was sent."""
    intent = make_intent(0)
    granted(approvals, intent)
    journal, client = MemoryJournal(), Client()
    root = project(tmp_path, live=LIVE)
    assert adapter(root, approvals, client, journal).submit(intent, now=NOW).accepted
    granted(restored, intent)
    with pytest.raises(LiveNotSent, match="déjà envoyée au courtier") as caught:
        adapter(root, restored, client, journal).submit(intent, now=NOW)
    assert isinstance(caught.value, LiveDisabled)
    assert caught.value.conditions == ()
    assert client.calls == ["submit"]
    entry = guard_entries(journal)[-1]
    assert entry["payload"]["refusals"] == [{"name": "idempotence", "code": "deja_envoyee"}]


def test_another_content_under_the_same_client_order_id_is_refused(
    tmp_path: Path, approvals: ApprovalStore, restored: ApprovalStore
) -> None:
    """The broker deduplicates on ``intent_id``: a second content under it is never sent."""
    intent, other = make_intent(0), make_intent(0, quantity=9)
    assert fingerprint(intent) != fingerprint(other)
    granted(approvals, intent)
    journal, client = MemoryJournal(), Client()
    root = project(tmp_path, live=LIVE)
    shown = LiveBook.model_validate(book_data(known_intents=frozenset({fingerprint(intent)})))
    adapter(root, approvals, client, journal).submit(intent, now=NOW)
    granted(restored, other)
    with pytest.raises(LiveNotSent):
        adapter(root, restored, client, journal, book=lambda *_: shown).submit(other, now=NOW)
    assert client.calls == ["submit"]


class Crash(BaseException):
    """The process dying while the broker is called: nothing after it runs."""


def test_a_crash_between_the_sending_and_the_answer_refuses_the_retry(
    tmp_path: Path, approvals: ApprovalStore, restored: ApprovalStore
) -> None:
    intent = make_intent(0)
    granted(approvals, intent)
    journal = AuditJournal(tmp_path / "journal" / "journal.jsonl")  # survives the "process"
    root = project(tmp_path, live=LIVE)

    class Dying(Client):
        def submit(self, given: OrderIntent, *, now: datetime) -> BrokerAck:
            self.calls.append("submit")
            raise Crash

    dying = Dying()
    with pytest.raises(Crash):
        adapter(root, approvals, dying, journal).submit(intent, now=NOW)
    steps = [p["step"] for p in journal.payloads(actor=SUBMIT_ACTOR, event="ORDER_STATE")]
    assert steps == ["envoi"]  # no answer: whether the broker got it is unknown
    granted(restored, intent)
    client = Client()  # a new process, a new adapter, the same journal
    with pytest.raises(LiveNotSent, match="déjà envoyée"):
        adapter(root, restored, client, journal).submit(intent, now=NOW)
    assert client.calls == []
    assert dying.calls == ["submit"]


def test_a_broker_error_is_journaled_and_the_retry_refused(
    tmp_path: Path, approvals: ApprovalStore, restored: ApprovalStore
) -> None:
    intent = make_intent(0)
    granted(approvals, intent)
    journal, client = MemoryJournal(), Client()
    client.error = ConnectionError("compte 12345678 : coupure")
    root = project(tmp_path, live=LIVE)
    with pytest.raises(ConnectionError):
        adapter(root, approvals, client, journal).submit(intent, now=NOW)
    assert [e["payload"]["step"] for e in sent_entries(journal)] == ["envoi", "erreur"]
    assert sent_entries(journal)[-1]["payload"]["error"] == "ConnectionError"
    assert "12345678" not in json.dumps(journal.entries, default=str)
    client.error = None
    granted(restored, intent)
    with pytest.raises(LiveNotSent):
        adapter(root, restored, client, journal).submit(intent, now=NOW)
    assert client.calls == ["submit"]


def test_a_sending_that_cannot_be_journaled_is_not_made(
    tmp_path: Path, approvals: ApprovalStore
) -> None:
    intent = make_intent(0)
    granted(approvals, intent)
    client = Client()
    journal = FailsOn(SUBMIT_ACTOR)
    live = adapter(project(tmp_path, live=LIVE), approvals, client, journal)
    with pytest.raises(LiveNotSent, match=r"envoi non journalisé \(OSError\)"):
        live.submit(intent, now=NOW)
    assert client.calls == []
    entry = guard_entries(journal)[-1]  # m5: the refusal itself is journaled
    assert entry["payload"]["refusals"] == [{"name": "idempotence", "code": "envoi_non_journalise"}]


def test_an_answer_that_cannot_be_journaled_leaves_the_sending_known(
    tmp_path: Path, approvals: ApprovalStore, restored: ApprovalStore
) -> None:
    """The order is out: its ack is returned; the entry ``envoi`` forbids a second one."""
    intent = make_intent(0)
    granted(approvals, intent)

    class AnswerLost(MemoryJournal):
        def append(self, **entry: Any) -> dict[str, Any]:
            payload = entry.get("payload") or {}
            if entry["actor"] == SUBMIT_ACTOR and payload.get("step") != "envoi":
                raise OSError("disque plein")
            return super().append(**entry)

    journal, client = AnswerLost(), Client()
    root = project(tmp_path, live=LIVE)
    assert adapter(root, approvals, client, journal).submit(intent, now=NOW).accepted
    granted(restored, intent)
    with pytest.raises(LiveNotSent):
        adapter(root, restored, client, journal).submit(intent, now=NOW)
    assert client.calls == ["submit"]


@pytest.mark.parametrize(
    "journal",
    [
        "unreadable",
        "malformed",
    ],
    ids=["unreadable", "malformed"],
)
def test_a_journal_of_sendings_that_cannot_be_read_refuses(
    tmp_path: Path, approvals: ApprovalStore, journal: Any
) -> None:
    if journal == "malformed":
        journal = MemoryJournal()
        journal.append(
            actor=SUBMIT_ACTOR, event="ORDER_STATE", request_id=f"{SUBMIT_REQUEST}x", payload=[]
        )
    else:  # the gate reads its own entries; only the sendings cannot be read

        class Unreadable(MemoryJournal):
            def payloads(self, *, actor: str, **query: Any) -> list[Any]:
                if actor == SUBMIT_ACTOR:
                    raise OSError("illisible")
                return super().payloads(actor=actor, **query)

        journal = Unreadable()
    intent = make_intent(0)
    granted(approvals, intent)
    client = Client()
    with pytest.raises(LiveNotSent) as caught:
        adapter(project(tmp_path, live=LIVE), approvals, client, journal).submit(intent, now=NOW)
    assert client.calls == []
    assert caught.value.reasons[0].startswith("envois au courtier illisibles")
    entry = guard_entries(journal)[-1]
    assert entry["payload"]["refusals"] == [{"name": "idempotence", "code": "journal_illisible"}]


def test_the_sendings_of_other_intents_do_not_block(
    tmp_path: Path, approvals: ApprovalStore
) -> None:
    first, second = make_intent(0), make_intent(1)
    granted(approvals, first)
    granted_later(approvals, second)
    journal, client = MemoryJournal(), Client()
    # The book shows the first order once sent: the day's count stays within the limit.
    shown = LiveBook.model_validate(book_data(known_intents=frozenset({fingerprint(first)})))
    seen = iter([LiveBook.model_validate(book_data()), shown])
    live = adapter(
        project(tmp_path, live=LIVE), approvals, client, journal, book=lambda *_: next(seen)
    )
    assert live.submit(first, now=NOW).accepted
    assert live.submit(second, now=NOW).accepted
    assert client.calls == ["submit", "submit"]
    assert [e["payload"]["intent_id"] for e in sent_entries(journal)] == [
        str(first.intent_id),
        str(first.intent_id),
        str(second.intent_id),
        str(second.intent_id),
    ]


@pytest.mark.parametrize(
    ("ack", "journaled"),
    [
        (
            BrokerAck(make_intent(0).intent_id, True, "x", duplicate=True, code=AckCode.DEJA_RECU),
            {"accepted": True, "code": "deja_recu", "duplicate": True},
        ),
        (
            BrokerAck(make_intent(0).intent_id, 1, "x", code="refus 12345678"),  # type: ignore[arg-type]
            {"accepted": False, "code": "inconnu", "duplicate": False},
        ),
        (None, {"accepted": False, "code": "inconnu", "duplicate": False}),
        (
            BrokerAck(make_intent(0).intent_id, True, "x", code=["liste"]),  # type: ignore[arg-type]
            {"accepted": True, "code": "inconnu", "duplicate": False},
        ),
    ],
    ids=["duplicate", "text-code", "no-ack", "unhashable-code"],
)
def test_the_answer_is_journaled_in_our_own_words_only(
    tmp_path: Path, approvals: ApprovalStore, ack: Any, journaled: dict[str, Any]
) -> None:
    """B197: a client's code outside our vocabulary reads ``inconnu``; its text never."""
    intent = make_intent(0)
    granted(approvals, intent)

    class Answering(Client):
        def submit(self, given: OrderIntent, *, now: datetime) -> Any:
            self.calls.append("submit")
            return ack

    journal = MemoryJournal()
    got = adapter(project(tmp_path, live=LIVE), approvals, Answering(), journal).submit(
        intent, now=NOW
    )
    assert got is ack
    answer = sent_entries(journal)[-1]["payload"]
    assert {k: answer[k] for k in journaled} == journaled
    assert "12345678" not in json.dumps(journal.entries, default=str)
