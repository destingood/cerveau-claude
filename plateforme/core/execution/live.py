"""The live adapter: a real broker behind the live Risk Gate and seven conditions, checked at
every submission (ADR-039, ADR-067, ADR-075).

No broker client exists in this phase (D8): :class:`LiveAdapter` wraps any
:class:`BrokerClient` and refuses to submit an order unless, at that very call (D9), read on its
own clock (B230), under a lock held across processes until the broker answers, the live Risk
Gate accepts it first (:class:`LiveRiskGate`, built by the adapter itself: ``live.yaml`` read,
never written, the book from a source passed in, every decision journaled; B353), then:

1. ``config/live.yaml`` is complete: ``enabled``, a broker named, every limit above 0 and a
   non-empty whitelist (R3, R7);
2. ``config/live.yaml``, ``governance/approvals/`` and every file in it belong to the
   Administrators group, which alone with SYSTEM may write them, or to root, as
   ``protect-live.ps1`` leaves them (B1, B2, ADR-003);
3. The user signed N3 or above for finance, citing a promotion report that exists (ADR-036, D7);
4. the effective finance level, min(written, signed), is N3 or above (D6);
5. the kill switch is not engaged (R4);
6. the intent has a granted, unexpired approval for ``live``, bound to its very content (D4);
7. the order keeps within ``live.yaml``: its instrument is whitelisted, and its size, the position,
   the day's loss, the day's order count and ``allow`` are checked. The live Risk Gate checks them
   in front; this condition stays closed for every order all the same (B200, B353, R7), until the
   user decides to open live with a broker and a source for its book: live stays closed.

The gate and the conditions are two layers, each enough to stop an order: the adapter builds the
gate from its root and journal, outside the injectable check, so that removing or replacing a
condition never removes it, and no caller can hand it another gate. Everything is read again
from disk at each submission: nothing is cached, so a change by the user, or the kill switch,
applies to the next call. A refusal of the
gate raises :class:`LiveGateRefused`, a false condition :class:`LiveDisabled`, which names every
failing condition; either way the client is never called. Once the gate and all seven conditions
hold, the approval is spent, once, before the submission (D4).

Cancelling and reading never add exposure: ``cancel``, ``cancel_all`` (the kill switch's move)
and the reads stay allowed whatever the conditions. Every call to the client is bounded by a
timeout shorter than the kill switch's target, which must be known, and raises
:class:`TimeoutError` past it (B171).
"""

from __future__ import annotations

import contextlib
import json
import math
import os
import threading
from collections.abc import Callable, Mapping
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, NoReturn, Protocol, TypeVar
from uuid import UUID

from core.approvals.store import ApprovalError, ApprovalState, ApprovalStore
from core.audit.chain import _exclusive_lock
from core.config.loader import LEVELS, MARKERS, Config, ConfigError, LiveConfig, load_config
from core.execution.broker import AccountStatement, AckCode, BrokerAck, BrokerOrder, FillBatch
from core.execution.intent import OrderIntent
from core.execution.ownership import protected
from core.governance.signatures import SIGNATURES_DIR, effective_autonomy, read_signatures
from core.policy.engine import kill_switch_engaged
from core.risk_gate.gate import RiskGateResult
from core.risk_gate.live import (
    NO_BOOK,
    JournaledOrder,
    LiveBook,
    evaluate_live,
    fingerprint,
    live_intent,
    refusal,
    schema_refusal,
)

LIVE_FILE = Path("config") / "live.yaml"
# Held from the gate to the broker's answer, across processes (M4): never under var/audit.
LIVE_LOCK = Path("var") / "live" / "gate.lock"
# Every intent sent to the broker, append-only, apart from the audit journal (m4).
LIVE_SENT = Path("var") / "live" / "sent.jsonl"
LIVE_REQUEST = "live-"  # the prefix of the gate's request ids in the journal
GUARD_REQUEST = "live-garde-"  # a refusal after the gate, journaled by the actor ``policy``
SUBMIT_ACTOR = "orchestrator"  # who journals a real order's sending and its answer
SUBMIT_REQUEST = "live-envoi-"  # their request ids: ``ORDER_STATE`` entries
NOT_EVALUATED = "condition non évaluée"
LIVE_DOMAIN = "finance"
LIVE_FROM = "N3"  # the lowest level that may reach a real broker (ADR-036)
_T = TypeVar("_T")


class Condition(StrEnum):
    """The seven conditions of a live submission (D9), in the order they are checked."""

    CONFIGURATION = "configuration_live"
    LIMITES = "limites_live"
    ACL = "acl"
    SIGNATURE = "signature_n3"
    NIVEAU = "niveau_effectif"
    KILL_SWITCH = "kill_switch"
    APPROBATION = "approbation"


Verdict = Mapping[Condition, str | None]  # None: the condition holds; else why it does not
Check = Callable[[OrderIntent, datetime], Verdict]
Limits = Callable[[LiveConfig, OrderIntent], str | None]  # condition 7: why not, or None
BookSource = Callable[[OrderIntent, datetime], LiveBook | None]  # None: no source


class LiveDisabled(Exception):
    """A submission refused before the broker: every failing condition, and why."""

    def __init__(self, failures: tuple[tuple[Condition, str], ...]) -> None:
        detail = " ; ".join(f"{condition} : {reason}" for condition, reason in failures)
        super().__init__(f"live refusé, aucun appel au courtier ({detail})")
        self.failures = failures

    @property
    def conditions(self) -> tuple[Condition, ...]:
        return tuple(condition for condition, _ in self.failures)


class LiveGateRefused(LiveDisabled):
    """A submission the live Risk Gate refused, before any condition is read: its reasons. A
    :class:`LiveDisabled`, so that whoever stops on one stops on both; no condition failed."""

    def __init__(self, reasons: tuple[str, ...]) -> None:
        Exception.__init__(
            self, f"live refusé par la Porte live, aucun appel au courtier ({' ; '.join(reasons)})"
        )
        self.failures = ()
        self.reasons = reasons


class LiveNotSent(LiveDisabled):
    """A submission refused after the gate and the conditions, before the broker: the intent
    was already sent, or its sending could not be journaled or ruled out (B353)."""

    def __init__(self, reason: str) -> None:
        Exception.__init__(self, f"live refusé, aucun appel au courtier ({reason})")
        self.failures = ()
        self.reasons = (reason,)


class BrokerClient(Protocol):
    """A real broker's client: the surface of ``BrokerAdapter``, without any guard (D8)."""

    def submit(self, intent: OrderIntent, *, now: datetime) -> BrokerAck: ...

    def cancel(self, intent_id: UUID, *, reason: str, now: datetime) -> bool: ...

    def cancel_all(self, *, reason: str, now: datetime) -> tuple[UUID, ...]: ...

    def open_orders(self) -> tuple[BrokerOrder, ...]: ...

    def account_snapshot(self) -> AccountStatement: ...

    def fills_since(self, cursor: int) -> FillBatch: ...


def _above_zero(value: object) -> bool:
    """A finite number above 0: an absent limit (None), a marker or NaN is not one."""
    return (
        isinstance(value, int | float)
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value > 0
    )


def live_incomplete(live: LiveConfig) -> str | None:
    """Why ``live.yaml`` does not allow a real order, or None (condition 1)."""
    if not live.enabled:
        return "enabled = false (R3)"
    if not live.broker.strip() or live.broker in MARKERS:
        return f"broker non défini ({live.broker.strip() or 'vide'})"
    zero = sorted(
        name for name, value in live.limits.model_dump().items() if not _above_zero(value)
    )
    if zero:
        return f"limites à 0 ou absentes : {', '.join(zero)}"
    if not live.instruments_whitelist:
        return "liste blanche vide"
    return None


NO_LIVE_GATE = (
    "taille, position, perte du jour, ordres du jour et allow de live.yaml : la Porte live les "
    "vérifie en amont, et cette condition reste fermée jusqu'à la décision de l'utilisateur "
    "(B200, B353, R7)"
)


def live_limits(live: LiveConfig, intent: OrderIntent) -> str | None:
    """Why the order does not keep within ``live.yaml``, or None (condition 7). The live Risk
    Gate checks the limits in front of the conditions (B353); this condition stays closed for
    every order, a second lock that only the user's decision opens (ADR-075)."""
    instrument = intent.instrument
    if not {instrument.symbol, instrument.isin} & set(live.instruments_whitelist):
        return f"{instrument.symbol} hors de la liste blanche"
    return NO_LIVE_GATE


class ActivationCheck:
    """The seven conditions, read from the files under ``root`` at each call (D9)."""

    def __init__(
        self,
        root: Path,
        approvals: ApprovalStore,
        *,
        owner: Callable[[Path], bool] = protected,
        load: Callable[[Path], Config] = load_config,
        limits: Limits = live_limits,
    ) -> None:
        self.root = root
        self.limits = limits
        self.approvals = approvals
        self.owner = owner
        self.load = load

    def __call__(self, intent: OrderIntent, now: datetime) -> Verdict:
        config: Config | str
        try:
            config = self.load(self.root / "config")
        except (ConfigError, OSError) as exc:
            config = f"configuration illisible ({type(exc).__name__})"
        signed = read_signatures(self.root)
        highest = signed.highest(LIVE_DOMAIN)
        verdict: dict[Condition, str | None] = {
            Condition.ACL: self._acl(),
            Condition.SIGNATURE: (
                None
                if LEVELS.index(highest) >= LEVELS.index(LIVE_FROM)
                else f"plus haut niveau signé {highest}, {LIVE_FROM} requis"
            ),
            Condition.KILL_SWITCH: (
                "kill switch engagé (R4)" if kill_switch_engaged(self.root) else None
            ),
            Condition.APPROBATION: self._approval(intent, now),
        }
        if isinstance(config, str):
            verdict[Condition.CONFIGURATION] = config
            verdict[Condition.LIMITES] = config
            verdict[Condition.NIVEAU] = config
        else:
            verdict[Condition.CONFIGURATION] = live_incomplete(config.live)
            verdict[Condition.LIMITES] = self.limits(config.live, intent)
            effective = effective_autonomy(config.autonomy, self.root, signed=signed)
            spec = effective.autonomy.domains.get(LIVE_DOMAIN)
            level = "absent" if spec is None else spec.level
            verdict[Condition.NIVEAU] = (
                None
                if spec is not None and LEVELS.index(spec.level) >= LEVELS.index(LIVE_FROM)
                else f"niveau effectif {level}, {LIVE_FROM} requis"
            )
        return verdict

    def _acl(self) -> str | None:
        """Why the live file, the signatures folder or a file in it is not out of reach, or
        None: a signature left writable could be replaced by one the user never wrote."""
        folder = self.root / SIGNATURES_DIR
        paths = [self.root / LIVE_FILE, folder]
        try:
            if folder.is_dir():
                paths += sorted(folder.rglob("*"))
        except OSError as exc:
            return f"contenu de {SIGNATURES_DIR.as_posix()} illisible ({type(exc).__name__})"
        loose = [p.relative_to(self.root).as_posix() for p in paths if not self.owner(p)]
        if loose:
            return f"accès non protégé : {', '.join(loose)} (protect-live.ps1)"
        return None

    def _approval(self, intent: OrderIntent, now: datetime) -> str | None:
        request = self.approvals.for_intent(intent.intent_id, now=now)
        if request is None:
            return "aucune demande d'approbation pour cette intention"
        if request.environment != "live":
            return f"approbation demandée pour {request.environment}, pas pour live"
        if request.state is not ApprovalState.ACCORDEE:
            return f"approbation {request.state}"  # an overdue one reads EXPIREE
        if request.intent_sha256 != fingerprint(intent):
            return "approbation accordée pour un autre contenu de l'intention"
        return None


def _code(reason: str) -> str:
    """The reason code journaled for a failed condition: its text may name what the journal
    must not hold (a path, an approval's detail), so only its kind is kept (ADR-071)."""
    if reason == NOT_EVALUATED:
        return "non_evaluee"
    if reason.startswith("conditions illisibles"):
        return "illisible"
    return "fausse"


def _answer(ack: object) -> dict[str, Any]:
    """The broker's answer as the journal keeps it: our closed vocabulary only, never its text
    (B197); a code outside it reads ``inconnu``, a flag that is not ``True`` reads false."""
    try:
        code = AckCode(getattr(ack, "code", None)).value
    except (ValueError, TypeError):
        code = AckCode.INCONNU.value
    return {
        "step": "reponse",
        "accepted": getattr(ack, "accepted", None) is True,
        "code": code,
        "duplicate": getattr(ack, "duplicate", None) is True,
    }


def no_live_book(intent: OrderIntent, now: datetime) -> LiveBook | None:
    """The book source while no broker is connected: there is no book, so the gate refuses."""
    del intent, now
    return None


class LiveJournal(Protocol):
    """What the gate needs of :class:`core.audit.chain.AuditJournal`: append, and read back."""

    def append(
        self,
        *,
        actor: str,
        event: str,
        request_id: str | None = None,
        versions: Mapping[str, str] | None = None,
        payload: Any = None,
        now: datetime | None = None,
    ) -> dict[str, Any]: ...

    def payloads(self, *, actor: str, event: str, request_prefix: str = "") -> list[Any]: ...


def bounded[R](name: str, call: Callable[[], R], timeout_s: float) -> R:
    """``call`` in a daemon thread, waited for at most ``timeout_s`` (B171). A call past it
    raises TimeoutError, one of ``NETWORK_ERRORS``: whether it reached the broker is unknown,
    and the thread is left to finish on its own; the next call does not wait for it."""
    results: list[R] = []
    errors: list[BaseException] = []

    def run() -> None:
        try:
            results.append(call())
        except BaseException as exc:  # handed to the caller below, whatever it is
            errors.append(exc)

    worker = threading.Thread(target=run, name=f"live-{name}", daemon=True)
    worker.start()
    worker.join(timeout_s)
    if errors:
        raise errors[0]
    if not results:
        raise TimeoutError(f"courtier : {name} sans réponse après {timeout_s} s (B171)")
    return results[0]


def journaled_orders(payloads: list[Any]) -> tuple[JournaledOrder, ...]:
    """The orders the live gate accepted, from its own journal entries (M4); an entry that
    cannot be read back raises, and the gate then refuses (R7)."""
    orders = []
    for payload in payloads:
        if payload["result"] == "ACCEPTE":
            fields = {
                "intent_sha256": payload["intent_sha256"],
                "decided_at": payload["decided_at"],
            }
            orders.append(JournaledOrder.model_validate(fields | payload["order"]))
    return tuple(orders)


def read_sent(path: Path) -> frozenset[str]:
    """The fingerprints and ``intent_id`` of every intent sent to the broker, from the send
    register (m4); absent, it is empty: the audit journal is read as well. A line that cannot
    be read raises, and the sending is refused: a record that cannot be read rules nothing out."""
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return frozenset()
    found: set[str] = set()
    for line in data.splitlines():
        entry = json.loads(line)
        found |= {str(entry["intent_sha256"]), str(entry["intent_id"])}
    return frozenset(found)


def append_sent(path: Path, own: str, named: str, now: datetime) -> None:
    """One line of the send register, written and synced before the broker is called."""
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps({"intent_sha256": own, "intent_id": named, "at": now.isoformat()})
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        os.write(fd, line.encode() + b"\n")
        os.fsync(fd)
    finally:
        os.close(fd)


def _order(intent: OrderIntent) -> dict[str, str | int]:
    """The order as the journal keeps it: the intent's own data, so that the next decision of
    the day counts it until the book shows it (M4); nothing of the account."""
    return {
        "symbol": intent.instrument.symbol,
        "side": intent.side,
        "quantity": intent.quantity,
        "limit_price": str(intent.limit_price),
        "currency": intent.instrument.currency,
    }


class LiveRiskGate:
    """The live Risk Gate over the files under ``root`` (B353, ADR-075), in front of the seven
    conditions.

    At each call, in this order: the kill switch, which refuses outright and asks nothing more
    (R4); ``config/live.yaml`` through the loader, never written; the book, from ``book``, waited
    for at most ``book_timeout_s``; the orders the gate accepted today, read back from the
    journal; then the decision time, read on ``clock`` once the book is in (m4), and
    :func:`evaluate_live`. Every decision, accepted or refused, is journaled as a ``POLICY`` entry
    of the actor ``risk_gate`` (R11): the checks, which hold no figure of the book, the reasons,
    the order's own data, the book's SHA-256 alone and, for an error, its type's name alone
    (ADR-071, B197): no broker name, no account, no position. An unreadable configuration or
    journal, a source in error or late, or a journal that refuses the entry refuses the order."""

    def __init__(
        self,
        root: Path,
        journal: LiveJournal,
        *,
        book_timeout_s: float,
        book: BookSource = no_live_book,
        load: Callable[[Path], Config] = load_config,
        clock: Callable[[], datetime] = lambda: datetime.now().astimezone(),
    ) -> None:
        if not math.isfinite(book_timeout_s) or book_timeout_s <= 0:
            raise ValueError("délai de lecture du livre : nombre de secondes > 0 attendu")
        self.root = root
        self.journal = journal
        self.book = book
        self.load = load
        self.clock = clock
        self.book_timeout_s = book_timeout_s

    def __call__(self, given: object) -> RiskGateResult:
        asked = self.clock()
        try:
            intent = live_intent(given)
        except Exception as exc:  # judged on nothing: refused, and journaled as such
            result = schema_refusal(exc)
            return self._journal(None, result, asked, None, None, {"intent": type(exc).__name__})
        errors: dict[str, str] = {}
        config: Config | None = None
        book: LiveBook | None = None
        now = asked
        if kill_switch_engaged(self.root):  # first of all, before any read (R4)
            result = refusal(intent, "kill_switch", "kill switch engagé (R4)")
        else:
            try:
                config = self.load(self.root / "config")
            except Exception as exc:  # whatever it is, an unread configuration refuses
                errors["config"] = type(exc).__name__
            book, missing = self._book(intent, asked, errors)
            journaled: tuple[JournaledOrder, ...] | None = None
            try:
                found = self.journal.payloads(
                    actor="risk_gate", event="POLICY", request_prefix=LIVE_REQUEST
                )
                journaled = journaled_orders(found)
            except Exception as exc:  # an unread journal could hide today's orders (M4)
                errors["journal"] = type(exc).__name__
            now = self.clock()  # once the book is in: its own time is never after it (m4)
            if config is None:
                reason = f"configuration illisible ({errors['config']})"
                result = refusal(intent, "configuration", reason)
            else:
                result = evaluate_live(
                    intent,
                    config.live,
                    book,
                    now=now,
                    missing_book=missing,
                    journaled=journaled,
                )
        return self._journal(intent, result, now, config, book, errors)

    def _book(
        self, intent: OrderIntent, asked: datetime, errors: dict[str, str]
    ) -> tuple[LiveBook | None, str]:
        try:
            book = bounded("book", lambda: self.book(intent, asked), self.book_timeout_s)
        except Exception as exc:  # only its type is kept: its text may name the account
            errors["book"] = type(exc).__name__
            return None, f"source du livre live en erreur ({errors['book']})"
        if book is not None and not isinstance(book, LiveBook):
            errors["book"] = type(book).__name__
            return None, f"source du livre live : LiveBook attendu ({errors['book']})"
        return book, NO_BOOK

    def _journal(
        self,
        intent: OrderIntent | None,
        result: RiskGateResult,
        now: datetime,
        config: Config | None,
        book: LiveBook | None,
        errors: dict[str, str],
    ) -> RiskGateResult:
        """Journal the decision; if the entry cannot be built or written, journal a bare refusal
        instead, and refuse: a decision without its trace is no decision (R11, m2). ``intent``
        is None when the object given was no valid intent."""
        named = None if result.intent_id is None else str(result.intent_id)
        request_id = f"{LIVE_REQUEST}{named or 'intention-invalide'}"
        try:
            payload = {
                "environment": "live",
                "decided_at": now.isoformat(),
                "intent_id": named,
                "intent_sha256": result.intent_sha256,
                "requested_quantity": result.requested_quantity,
                "quantity": result.quantity,
                "order": None if intent is None else _order(intent),
                **result.policy_payload(),
                "reasons": list(result.reasons),
                "book_sha256": None if book is None else book.sha256(),
                "errors": errors,
            }
            self.journal.append(
                actor="risk_gate",
                event="POLICY",
                request_id=request_id,
                versions={} if config is None else {"config": config.digest},
                payload=payload,
                now=now,
            )
            return result
        except Exception as exc:
            name = type(exc).__name__
        reason = f"journal d'audit indisponible ({name}) : aucune décision sans trace (R11)"
        refused = result if intent is None else refusal(intent, "journal", reason)
        bare = {
            "environment": "live",
            "intent_id": named,
            "result": "REFUSE",
            "reasons": list(refused.reasons),
            "errors": errors | {"journal": name},
        }
        with contextlib.suppress(Exception):  # nothing more can be written: the order is refused
            self.journal.append(
                actor="risk_gate", event="POLICY", request_id=request_id, payload=bare, now=now
            )
        return refused


class LiveAdapter:
    """``BrokerAdapter`` over a real client; only ``submit`` needs the gate and the seven
    conditions.

    The adapter builds its own :class:`LiveRiskGate` from ``root``, ``journal`` and ``book``: no
    caller hands it a gate, which could be any callable (m5). ``submit`` holds the lock
    ``var/live/gate.lock`` from the gate to the broker's answer, across processes, so that two
    orders are never judged on the same book (M4). It validates the intent again and keeps only
    that copy (an instance built without validation, or a subclass, is refused, M3); judges the
    gate, the conditions and the approval's expiry on ``clock``, never on the caller's ``now``
    (B230); and lets the conditions be read only on an ``ACCEPTE`` of the gate for this very
    intent, at its very quantity, fingerprinted by :func:`fingerprint`.

    After the gate, each refusal leaves one ``POLICY`` entry of the actor ``policy``: the
    conditions that failed and their reason codes, the intent's fingerprint, nothing of the
    account (ADR-071); a journal that refuses it does not change the refusal. The gate's
    ``ACCEPTE`` of such an intent stays counted among the orders of the day and of the hour:
    the conservative side. An intent is sent once (B353): under the lock, the journal and the
    send register ``var/live/sent.jsonl`` are read for an earlier sending of its fingerprint or
    of its ``intent_id`` (the client order id the broker deduplicates on, ADR-032), then the
    register and an entry ``envoi`` are written before the call, its answer after; an earlier
    one in either, a record that cannot be read or an entry that cannot be written refuses
    (:class:`LiveNotSent`), and the gate refuses an intent the broker already shows. A crash
    between the two entries leaves the ``envoi``: the retry is refused, the broker's own record
    decides what was sent. An object that is no valid intent, and a lock that cannot be taken,
    are refused and journaled too (m5)."""

    def __init__(
        self,
        client: BrokerClient,
        approvals: ApprovalStore,
        check: Check,
        *,
        root: Path,
        journal: LiveJournal,
        call_timeout_s: float,
        kill_target_s: float | None,
        book: BookSource = no_live_book,
        clock: Callable[[], datetime] = lambda: datetime.now().astimezone(),
    ) -> None:
        if not math.isfinite(call_timeout_s) or call_timeout_s <= 0:
            raise ValueError("délai d'appel au courtier : nombre de secondes > 0 attendu")
        if kill_target_s is None or not math.isfinite(kill_target_s):
            # An unknown target cannot bound the calls: no live adapter until it is set.
            raise ValueError("cible du kill switch inconnue ou invalide (A_DEFINIR refusé, R4, R7)")
        if call_timeout_s >= kill_target_s:
            raise ValueError(
                f"délai d'appel {call_timeout_s} s : il doit rester sous la cible du kill switch "
                f"({kill_target_s} s, B171)"
            )
        self._client = client
        self._approvals = approvals
        self._check = check
        self._gate = LiveRiskGate(
            root, journal, book_timeout_s=call_timeout_s, book=book, clock=clock
        )
        self._journal = journal
        self._lock = root / LIVE_LOCK
        self._sent_path = root / LIVE_SENT
        self._timeout_s = call_timeout_s
        self._clock = clock

    def submit(self, intent: OrderIntent, *, now: datetime) -> BrokerAck:
        del now  # the caller's time is not trusted (B230)
        try:
            checked = live_intent(intent)
        except Exception as exc:  # never this object: a copy validated from its content
            refused = LiveGateRefused((f"intention invalide ({type(exc).__name__})",))
            refused.__cause__ = exc
            self._refuse(None, self._clock(), (("schema", "intention_invalide"),), refused)
        with contextlib.ExitStack() as held:
            try:
                held.enter_context(_exclusive_lock(self._lock))
            except Exception as exc:  # no lock, no judgement on a shared book (M4, R7)
                reason = f"verrou des envois live indisponible ({type(exc).__name__})"
                refused = LiveNotSent(reason)
                refused.__cause__ = exc
                self._refuse(checked, self._clock(), (("verrou", "indisponible"),), refused)
            return self._submit(checked)

    def _submit(self, intent: OrderIntent) -> BrokerAck:
        self._pass_gate(intent)
        now = self._clock()
        try:
            verdict = self._check(intent, now)
            reasons = {c: verdict.get(c, NOT_EVALUATED) for c in Condition}
        except Exception as exc:  # conditions that cannot be read do not hold (R7)
            reasons = dict.fromkeys(Condition, f"conditions illisibles ({type(exc).__name__})")
        failures = tuple((c, reason) for c, reason in reasons.items() if reason is not None)
        if failures:
            codes = tuple((c, _code(reason)) for c, reason in failures)
            self._refuse(intent, now, codes, LiveDisabled(failures))
        request = self._approvals.for_intent(intent.intent_id, now=now)
        if request is None:
            gone = ((Condition.APPROBATION, "demande disparue avant l'envoi"),)
            refused = LiveDisabled(gone)
            self._refuse(intent, now, ((Condition.APPROBATION, "demande_disparue"),), refused)
        try:
            self._approvals.consume(request.approval_id, intent_sha256=fingerprint(intent), now=now)
        except ApprovalError as exc:
            refused = LiveDisabled(((Condition.APPROBATION, str(exc)),))
            refused.__cause__ = exc
            spent = ((Condition.APPROBATION, "approbation_non_consommee"),)
            self._refuse(intent, now, spent, refused)
        self._send_once(intent, now)
        try:
            ack = self._bounded("submit", lambda: self._client.submit(intent, now=now))
        except Exception as exc:  # reached the broker or not, unknown: never sent again
            self._record(intent, now, {"step": "erreur", "error": type(exc).__name__})
            raise
        self._record(intent, now, _answer(ack))
        return ack

    def _refuse(
        self,
        intent: OrderIntent | None,
        now: datetime,
        codes: tuple[tuple[str, str], ...],
        refused: LiveDisabled,
    ) -> NoReturn:
        """Journal a refusal of the adapter, then raise ``refused``, journaled or not (R11):
        each condition, or step, that refused and its reason code, the intent's fingerprint
        (None for an object that is no valid intent); no reason text, no figure of the
        account, no broker (ADR-071)."""
        named = None if intent is None else str(intent.intent_id)
        payload = {
            "environment": "live",
            "decided_at": now.isoformat(),
            "intent_id": named,
            "intent_sha256": None if intent is None else fingerprint(intent),
            "result": "REFUSE",
            "refusals": [{"name": str(name), "code": code} for name, code in codes],
        }
        try:
            self._journal.append(
                actor="policy",
                event="POLICY",
                request_id=f"{GUARD_REQUEST}{named or 'intention-invalide'}",
                payload=payload,
                now=now,
            )
        except Exception as exc:  # the order is refused all the same
            raise refused from exc
        raise refused

    def _send_once(self, intent: OrderIntent, now: datetime) -> None:
        """Refuse an intent already sent to the broker, then record that it is being sent,
        before the call (B353): under the lock, nothing else can send it in between.

        Two records are read and written: the audit journal (``ORDER_STATE`` of
        ``orchestrator``) and the send register ``var/live/sent.jsonl``, append-only, kept
        apart from ``var/audit`` (m4). A sending found in either refuses, so a journal moved,
        truncated or replaced, or a register lost, alone hides nothing; the broker's own
        record of the day (``known_intents``) is checked by the gate in front. Either record
        unreadable, or either entry impossible to write, refuses: a second order could not be
        ruled out, or the first would leave no trace."""
        own, named = fingerprint(intent), str(intent.intent_id)
        try:
            sent = self._journal.payloads(
                actor=SUBMIT_ACTOR, event="ORDER_STATE", request_prefix=SUBMIT_REQUEST
            )
            again = any(p["intent_sha256"] == own or p["intent_id"] == named for p in sent)
        except Exception as exc:
            reason = f"envois au courtier illisibles ({type(exc).__name__}) : doublon possible"
            self._refuse(intent, now, (("idempotence", "journal_illisible"),), LiveNotSent(reason))
        try:
            registered = read_sent(self._sent_path)
        except Exception as exc:
            reason = f"registre des envois illisible ({type(exc).__name__}) : doublon possible"
            self._refuse(intent, now, (("idempotence", "registre_illisible"),), LiveNotSent(reason))
        if again or own in registered or named in registered:
            reason = "intention déjà envoyée au courtier : jamais deux fois (idempotence)"
            self._refuse(intent, now, (("idempotence", "deja_envoyee"),), LiveNotSent(reason))
        try:
            append_sent(self._sent_path, own, named, now)
        except Exception as exc:
            reason = f"envoi non enregistré ({type(exc).__name__}) : aucun ordre sans trace"
            code = (("idempotence", "registre_non_ecrit"),)
            self._refuse(intent, now, code, LiveNotSent(reason))
        try:
            self._journal.append(
                actor=SUBMIT_ACTOR,
                event="ORDER_STATE",
                request_id=f"{SUBMIT_REQUEST}{named}",
                payload=self._sent(intent, {"step": "envoi"}),
                now=now,
            )
        except Exception as exc:
            reason = f"envoi non journalisé ({type(exc).__name__}) : aucun ordre sans trace (R11)"
            code = (("idempotence", "envoi_non_journalise"),)
            self._refuse(intent, now, code, LiveNotSent(reason))

    def _sent(self, intent: OrderIntent, fields: dict[str, Any]) -> dict[str, Any]:
        return {
            "environment": "live",
            "intent_id": str(intent.intent_id),  # the client order id (ADR-032)
            "intent_sha256": fingerprint(intent),
        } | fields

    def _record(self, intent: OrderIntent, now: datetime, fields: dict[str, Any]) -> None:
        """Journal the broker's answer, or its error's type: the code, never its text (B197).
        The order is out: a journal that refuses it changes nothing, the entry ``envoi``
        already forbids a second one."""
        with contextlib.suppress(Exception):
            self._journal.append(
                actor=SUBMIT_ACTOR,
                event="ORDER_STATE",
                request_id=f"{SUBMIT_REQUEST}{intent.intent_id}",
                payload=self._sent(intent, fields),
                now=now,
            )

    def _pass_gate(self, intent: OrderIntent) -> None:
        """Raise :class:`LiveGateRefused` unless the gate accepts this very order (B353)."""
        try:
            result = self._gate(intent)
            refused, reasons = result.result == "REFUSE", tuple(result.reasons)
            accepted = (
                result.result == "ACCEPTE"
                and result.intent_sha256 == fingerprint(intent)
                and result.quantity == intent.quantity
            )
        except Exception as exc:  # a gate that cannot answer refuses (R7)
            raise LiveGateRefused((f"Porte live en erreur ({type(exc).__name__})",)) from exc
        if refused:
            raise LiveGateRefused(reasons)
        if not accepted:  # a reduction, or a verdict on another content: never this order
            raise LiveGateRefused(("la Porte live n'accepte pas cet ordre tel quel",))

    def cancel(self, intent_id: UUID, *, reason: str, now: datetime) -> bool:
        return self._bounded(
            "cancel", lambda: self._client.cancel(intent_id, reason=reason, now=now)
        )

    def cancel_all(self, *, reason: str, now: datetime) -> tuple[UUID, ...]:
        return self._bounded("cancel_all", lambda: self._client.cancel_all(reason=reason, now=now))

    def open_orders(self) -> tuple[BrokerOrder, ...]:
        return self._bounded("open_orders", self._client.open_orders)

    def account_snapshot(self) -> AccountStatement:
        return self._bounded("account_snapshot", self._client.account_snapshot)

    def fills_since(self, cursor: int) -> FillBatch:
        return self._bounded("fills_since", lambda: self._client.fills_since(cursor))

    def _bounded(self, name: str, call: Callable[[], _T]) -> _T:
        return bounded(name, call, self._timeout_s)
