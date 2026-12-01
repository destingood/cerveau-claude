"""The user's own figures, proved by their message itself (B360, ADR-076).

Before B360, Claude Code copied the user's words into ``citations_utilisateur`` and the bridge
believed them. Now a ``UserPromptSubmit`` hook (``.claude/hooks/record_prompt.py``) journals each
message the user sends, by its numbers and dates only: for each one, its canonical keys, each as a
keyed ``user-figure`` digest with its own nonce (``core.audit.keyed``), and its sign. Neither the
text nor a number goes to the journal in clear (R6). The bridge learns the session of a
``verifier`` call through the entry the ``PreToolUse`` hook (``guard_bridge.py``) writes just
before it (the *handshake*): the session, the prompt, the call and the digest of the normalised
draft. It then loads that session's figures (``session_evidence``) and traces the draft with them.
The ``Stop`` hook (``guard_answer.py``) asks for a verification of the final answer itself.

Keys (``said_keys``): what makes two writings of a number the same claim.

- A number: its value, the tolerance its writing gives (half a unit of its last digit, times its
  scale), percent and currency: ``25 000 €`` and ``25000 euros`` are one key, ``25 k€`` and
  ``2,5 millions`` keep their rounding (``25 k€`` is not ``25 000 €``). In words, ``mille`` is part
  of the integer, as one says ``deux mille vingt-six``: ``vingt-cinq mille euros`` is
  ``25 000 €``; a scale of a million or more rounds, as in digits (``trois millions`` is
  ``3 millions``). An ambiguous writing (``1,234``) gives one key per reading.
- A date: each key its reading needs (``dates.py``): a day, a month, a day without its year, a
  time, a duration.

A draft number is the user's when one of its keys is a key of one of their numbers, with a sign
that agrees and without being given as a computed metric (``metrics.py``); a draft date when every
key of one of its readings is a key of their dates. Matching a digest needs the key, and each
digest is checked with its own nonce (``Digester.matches``): the journal confirms nothing to whoever
lacks the key, and a digest the bridge took of an argument (domain ``bridge-argument``) is never a
``user-figure`` one.

Standard library only: the hooks import it with whatever Python runs them.
"""

from __future__ import annotations

import re
import unicodedata
import uuid
from collections.abc import Callable, Container, Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Final

from core.audit.chain import AuditJournal
from core.audit.keyed import Digester
from core.verification.dates import DateKey, DateMention, extract_dates
from core.verification.numbers import (
    NumberMention,
    Sign,
    Support,
    extract_numbers,
    masked,
    sign_agrees,
)

HOOK_SOURCE: Final = "claude_code_hook"
USER_ORIGIN: Final = "utilisateur"
FIGURE_DOMAIN: Final = "user-figure"
DRAFT_DOMAIN: Final = "bridge-argument"  # the draft is an argument of `verifier`
# request_id prefixes, each followed by the session id and ``:``: a reader takes one session's
# entries without opening the others' payloads.
MESSAGE_PREFIX: Final = "cc-message:"  # a user message (record_prompt)
BRIDGE_PREFIX: Final = "cc-pont:"  # the session's first bridge call (guard_bridge)
REQUEST_PREFIX: Final = "cc-verifier:"  # a `verifier` call, the handshake (guard_bridge)
ANSWER_PREFIX: Final = "cc-reponse:"  # what the Stop hook decided (guard_answer)
VERIFIED_PREFIX: Final = "mcp-verification:"  # a verification by the bridge
MAX_FIGURES: Final = 1000  # numbers and dates kept per message: beyond, only false refusals
MAX_ID_CHARS: Final = 128
_SESSION = re.compile(r"[A-Za-z0-9_-]{1,128}")
_DIGIT = re.compile(r"\d")
_WORD_DECIMALS = re.compile(r"(?i)\b(?:virgule|point)\b")
_MILLION = Decimal(10) ** 6
_UNIT = Decimal("0.5")
Matcher = Callable[[str, str], bool]  # (candidate key, stored key or digest)


def normalise_answer(text: str) -> str:
    """The text a verification covers: NFC, every run of white space one space, stripped."""
    return " ".join(unicodedata.normalize("NFC", text).split())


def _decimal(value: Decimal) -> str:
    return format(value.normalize(), "f")


def number_keys(mention: NumberMention) -> frozenset[str]:
    """The keys of a number: one per reading (a fraction reading of a percentage excluded)."""
    words = _DIGIT.search(mention.text) is None
    unit = f"{'%' if mention.percent else ''}:{mention.currency or ''}"
    keys = set()
    for reading in mention.readings:
        if reading.fraction:
            continue
        tolerance = reading.tolerance
        exact_words = words and _WORD_DECIMALS.search(mention.text) is None
        if exact_words and reading.value < _MILLION and tolerance > _UNIT:
            tolerance = _UNIT  # « vingt-cinq mille » is 25 000, not 25 k
        keys.add(f"nombre:{_decimal(reading.value)}:{_decimal(tolerance)}:{unit}")
    return frozenset(keys)


def _date_value(value: object) -> str:
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, tuple):
        return ",".join(str(part) for part in value)
    return str(value)


def date_keys(keys: Iterable[DateKey]) -> frozenset[str]:
    return frozenset(f"{kind}:{_date_value(value)}" for kind, value in keys)


def said_keys(mention: NumberMention | DateMention) -> frozenset[str]:
    """Every key a mention of the user's message gives: a number's readings, or all the keys of
    all the readings of a date."""
    if isinstance(mention, NumberMention):
        return number_keys(mention)
    readings = [mention.keys, *(keys for _kind, keys in mention.alternatives)]
    return frozenset(key for keys in readings for key in date_keys(keys))


@dataclass(frozen=True)
class SaidNumber:
    stored: tuple[str, ...]  # its keys, or their digests
    sign: Sign | None


@dataclass(frozen=True)
class UserSaid:
    """What the user's messages of a session said: their numbers (stored keys and sign) and their
    dates (stored keys); ``match`` compares a candidate key to a stored one."""

    numbers: tuple[SaidNumber, ...]
    dates: tuple[str, ...]
    match: Matcher

    @classmethod
    def of_texts(cls, texts: Iterable[str]) -> UserSaid:
        """The keys of ``texts`` in clear, compared as they are: for tests and for a caller that
        already holds the user's own words (never Claude's copy of them)."""
        numbers: list[SaidNumber] = []
        dates: set[str] = set()
        for text in texts:
            mentions, found = figures(text)
            numbers += [SaidNumber(tuple(sorted(number_keys(m))), m.sign) for m in mentions]
            dates |= {key for d in found for key in said_keys(d)}
        return cls(tuple(numbers), tuple(sorted(dates)), str.__eq__)

    def number(self, mention: NumberMention) -> bool:
        """``mention`` says one of the user's numbers, with a sign that agrees, and is no metric."""
        keys = number_keys(mention)
        if mention.metric is not None or not keys:
            return False
        for said in self.numbers:
            if sign_agrees(mention, Support(frozenset(), USER_ORIGIN, sign=said.sign)) and any(
                self.match(key, stored) for stored in said.stored for key in keys
            ):
                return True
        return False

    def date(self, keys: frozenset[DateKey]) -> bool:
        """Every key of this reading of a draft date is a key of the user's dates."""
        wanted = date_keys(keys)
        return bool(wanted) and all(
            any(self.match(key, stored) for stored in self.dates) for key in wanted
        )


NOTHING_SAID: Final = UserSaid((), (), str.__eq__)


def figures(text: str) -> tuple[list[NumberMention], list[DateMention]]:
    """The numbers and dates of a message, read as a draft is read."""
    return extract_numbers(text), extract_dates(masked(text))


def has_figures(text: str) -> bool:
    numbers, dates = figures(text)
    return bool(numbers or dates)


def session_id_of(value: object) -> str:
    """A session id fit for a request_id prefix; anything else raises ``ValueError``."""
    if not isinstance(value, str) or _SESSION.fullmatch(value) is None:
        raise ValueError("identifiant de session absent ou illisible")
    return value


def _short(value: object) -> str:
    return value[:MAX_ID_CHARS] if isinstance(value, str) else ""


def _request_id(prefix: str, session_id: str) -> str:
    return f"{prefix}{session_id_of(session_id)}:{uuid.uuid4().hex[:16]}"


def draft_digest(digester: Digester, text: str) -> str:
    """The digest of a normalised draft or answer: keyed, with its own nonce."""
    return digester.digest(DRAFT_DOMAIN, {"brouillon": normalise_answer(text)})


def draft_matches(digester: Digester, text: str, digest: object) -> bool:
    return isinstance(digest, str) and digester.matches(
        DRAFT_DOMAIN, {"brouillon": normalise_answer(text)}, digest
    )


# --- writers ------------------------------------------------------------------------------------


def record_prompt(
    journal: AuditJournal, digester: Digester, session_id: str, prompt_id: object, prompt: str
) -> dict[str, Any]:
    """Journal a user message by the keyed digests of its numbers and dates, and their counts;
    never its text nor a number in clear. Returns the payload written."""
    mentions, found = figures(prompt)
    total = len(mentions) + len(found)
    numbers = [
        {
            "empreintes": [digester.digest(FIGURE_DOMAIN, k) for k in sorted(number_keys(m))],
            "signe": m.sign,
        }
        for m in mentions[:MAX_FIGURES]
    ]
    room = max(0, MAX_FIGURES - len(mentions))
    date_set = sorted({key for d in found[:room] for key in said_keys(d)})
    dates = [digester.digest(FIGURE_DOMAIN, key) for key in date_set]
    payload: dict[str, Any] = {
        "source": HOOK_SOURCE,
        "type": "message_utilisateur",
        "session_id": session_id_of(session_id),
        "prompt_id": _short(prompt_id),
        "digest_key_id": digester.key_id,
        "nombres": numbers,
        "dates": dates,
        "comptes": {
            "nombres": len(mentions),
            "dates": len(found),
            "empreintes": sum(len(n["empreintes"]) for n in numbers) + len(dates),
        },
        "tronque": total > MAX_FIGURES,
    }
    journal.append(
        actor="interface",
        event="DECISION",
        request_id=_request_id(MESSAGE_PREFIX, session_id),
        payload=payload,
    )
    return payload


def record_bridge_used(journal: AuditJournal, session_id: str, tool_use_id: object) -> None:
    """The session's first bridge call: from now on its answers are checked (guard_answer)."""
    journal.append(
        actor="interface",
        event="DECISION",
        request_id=_request_id(BRIDGE_PREFIX, session_id),
        payload={
            "source": HOOK_SOURCE,
            "type": "pont_utilise",
            "session_id": session_id,
            "tool_use_id": _short(tool_use_id),
        },
    )


def record_request(
    journal: AuditJournal,
    digester: Digester,
    session_id: str,
    prompt_id: object,
    tool_use_id: object,
    draft: str,
) -> str:
    """The handshake of a `verifier` call, journaled before the bridge receives it; returns its
    id, which the bridge's verification cites (``poignee``)."""
    handshake = uuid.uuid4().hex
    journal.append(
        actor="interface",
        event="DECISION",
        request_id=_request_id(REQUEST_PREFIX, session_id),
        payload={
            "source": HOOK_SOURCE,
            "type": "verification_demandee",
            "id": handshake,
            "session_id": session_id,
            "prompt_id": _short(prompt_id),
            "tool_use_id": _short(tool_use_id),
            "brouillon": draft_digest(digester, draft),
            "digest_key_id": digester.key_id,
        },
    )
    return handshake


def record_answer(
    journal: AuditJournal,
    session_id: str,
    prompt_id: object,
    *,
    decision: str,
    reason: str,
    digest: str | None,
    key_id: str | None,
    continuing: bool,
) -> None:
    """What the Stop hook decided about a final answer: its digest only, never its text."""
    journal.append(
        actor="policy",
        event="POLICY",
        request_id=_request_id(ANSWER_PREFIX, session_id),
        payload={
            "source": HOOK_SOURCE,
            "type": "reponse_finale",
            "decision": decision,
            "raison": reason,
            "session_id": session_id,
            "prompt_id": _short(prompt_id),
            "brouillon": digest,
            "digest_key_id": key_id,
            "stop_hook_active": continuing,
        },
    )


# --- readers ------------------------------------------------------------------------------------


def _session_payloads(
    journal: AuditJournal, prefix: str, session_id: str, kind: str, *, actor: str = "interface"
) -> list[dict[str, Any]]:
    """One session's payloads of one type; a payload that is not one is left out. An unreadable
    journal raises ``AuditError``: the callers fail closed."""
    event = "POLICY" if actor == "policy" else "DECISION"
    found = journal.payloads(
        actor=actor, event=event, request_prefix=f"{prefix}{session_id_of(session_id)}:"
    )
    return [
        p
        for p in found
        if isinstance(p, dict) and p.get("type") == kind and p.get("session_id") == session_id
    ]


def bridge_used(journal: AuditJournal, session_id: str) -> bool:
    return bool(_session_payloads(journal, BRIDGE_PREFIX, session_id, "pont_utilise"))


def last_answer(journal: AuditJournal, session_id: str) -> dict[str, Any] | None:
    """The Stop hook's latest decision in this session, if any."""
    found = _session_payloads(journal, ANSWER_PREFIX, session_id, "reponse_finale", actor="policy")
    return found[-1] if found else None


def verifications(journal: AuditJournal, session_id: str) -> list[dict[str, Any]]:
    """The bridge's verifications of this session, in journal order."""
    return _session_payloads(journal, VERIFIED_PREFIX, session_id, "verification")


def _strings(value: object) -> tuple[str, ...] | None:
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return tuple(value)
    return None


def session_evidence(journal: AuditJournal, session_id: str, digester: Digester) -> UserSaid:
    """The figures of the user's messages of this session, as journaled by ``record_prompt``; a
    malformed entry adds nothing (a missing figure only refuses)."""
    numbers: list[SaidNumber] = []
    dates: list[str] = []
    for payload in _session_payloads(journal, MESSAGE_PREFIX, session_id, "message_utilisateur"):
        for item in payload.get("nombres") or ():
            stored = _strings(item.get("empreintes")) if isinstance(item, dict) else None
            sign = item.get("signe") if isinstance(item, dict) else None
            if stored is not None and sign in ("+", "-", None):
                numbers.append(SaidNumber(stored, sign))
        dates += _strings(payload.get("dates")) or ()

    def match(key: str, digest: str) -> bool:
        return digester.matches(FIGURE_DOMAIN, key, digest)

    return UserSaid(tuple(numbers), tuple(dates), match)


@dataclass(frozen=True)
class Handshake:
    id: str
    session_id: str
    prompt_id: str
    tool_use_id: str
    digest: str


def find_handshake(
    journal: AuditJournal, digester: Digester, draft: str, consumed: Container[str] = ()
) -> Handshake | None:
    """The latest handshake of this draft that no verification has used yet, or ``None``."""
    found = journal.payloads(actor="interface", event="DECISION", request_prefix=REQUEST_PREFIX)
    for payload in reversed(found):
        if not isinstance(payload, dict) or payload.get("type") != "verification_demandee":
            continue
        fields = [payload.get(name) for name in ("id", "session_id", "prompt_id", "tool_use_id")]
        digest = payload.get("brouillon")
        if not all(isinstance(value, str) for value in [*fields, digest]):
            continue
        handshake = Handshake(*(str(value) for value in fields), digest=str(digest))
        if handshake.id in consumed or _SESSION.fullmatch(handshake.session_id) is None:
            continue
        if draft_matches(digester, draft, handshake.digest):
            return handshake
    return None


def consumed_handshakes(journal: AuditJournal) -> frozenset[str]:
    """The handshakes the bridge's verifications already cite: each serves once."""
    found = journal.payloads(actor="interface", event="DECISION", request_prefix=VERIFIED_PREFIX)
    return frozenset(
        str(p["poignee"])
        for p in found
        if isinstance(p, dict) and isinstance(p.get("poignee"), str)
    )


def verified(
    entries: Sequence[dict[str, Any]], digester: Digester, prompt_id: object, answer: str
) -> bool:
    """A verification of this prompt says ``ok`` for exactly this answer (normalised)."""
    wanted = _short(prompt_id)
    for payload in reversed(entries):
        check = payload.get("verification")
        if (
            payload.get("prompt_id") == wanted
            and isinstance(check, dict)
            and check.get("ok") is True
            and draft_matches(digester, answer, payload.get("brouillon"))
        ):
            return True
    return False


__all__ = [
    "ANSWER_PREFIX",
    "BRIDGE_PREFIX",
    "DRAFT_DOMAIN",
    "FIGURE_DOMAIN",
    "HOOK_SOURCE",
    "MAX_FIGURES",
    "MESSAGE_PREFIX",
    "NOTHING_SAID",
    "REQUEST_PREFIX",
    "USER_ORIGIN",
    "VERIFIED_PREFIX",
    "Handshake",
    "SaidNumber",
    "UserSaid",
    "bridge_used",
    "consumed_handshakes",
    "date_keys",
    "draft_digest",
    "draft_matches",
    "figures",
    "find_handshake",
    "has_figures",
    "last_answer",
    "normalise_answer",
    "number_keys",
    "record_answer",
    "record_bridge_used",
    "record_prompt",
    "record_request",
    "said_keys",
    "session_evidence",
    "session_id_of",
    "verifications",
    "verified",
]
