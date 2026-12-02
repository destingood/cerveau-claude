"""An ``offres`` link proved by the user's own message (ADR-080, review of PR2).

In the usage folder, ``offres`` in ``lien`` mode reads an address only if the user wrote it in a
message of the session. The pieces, as for the figures of ``verifier`` (B360, ADR-076):

- ``record_prompt`` (``core.verification.user_said``) journals each message's addresses in normal
  form (``core.verification.links``), each as a keyed ``user-link`` digest with its own nonce,
  sealed with the message's entry; never an address in clear (R6).
- The ``PreToolUse`` hook ``guard_bridge`` journals, before the bridge receives an ``appeler``
  call of ``offres`` in ``lien`` mode, a sealed *handshake*: the session, the prompt, the call
  and the keyed digest (``bridge-argument``) of the address in normal form
  (``record_link_request``); if it cannot, the call is refused.
- The bridge takes the latest unused handshake of that address (``find_link_handshake``), of
  its session once bound, binds to its session as ``verifier`` does, and reads the address only
  if one of that session's messages holds it (``user_gave``). Each handshake serves once: the
  bridge's check cites it (``record_link_check``). Without a handshake, a session or a matching
  digest, it refuses before any network call.

A digest of one domain never matches in another (``core.audit.keyed``): the digest of an address
the bridge took as an argument is no proof that the user wrote it.

Standard library only, like ``user_said``.
"""

from __future__ import annotations

import uuid
from collections.abc import Container
from typing import Any, Final

from core.audit.chain import AuditJournal
from core.audit.keyed import Digester
from core.verification.links import LINK_DOMAIN, exact_link
from core.verification.user_said import (
    DRAFT_DOMAIN,
    HOOK_SOURCE,
    MAX_ID_CHARS,
    MESSAGE_PREFIX,
    AmbiguousHandshake,
    Handshake,
    entries,
    prompt_id_of,
    seal,
    sealed,
    session_id_of,
)

LINK_REQUEST_PREFIX: Final = "cc-lien:"  # an offres link call, the handshake (guard_bridge)
LINK_CHECK_PREFIX: Final = "mcp-lien:"  # the bridge's check of a link, which uses a handshake
REQUESTED: Final = "lien_demande"
CHECKED: Final = "lien_verifie"


def _request_id(prefix: str, session_id: str) -> str:
    return f"{prefix}{session_id_of(session_id)}:{uuid.uuid4().hex[:16]}"


def link_digest(digester: Digester, link: str) -> str:
    """The digest a handshake keeps of an address in normal form: an argument of the call."""
    return digester.digest(DRAFT_DOMAIN, {"lien": link})


def record_link_request(
    journal: AuditJournal,
    digester: Digester,
    session_id: str,
    prompt_id: object,
    tool_use_id: object,
    url: str,
) -> str:
    """The handshake of an ``offres`` link call, journaled before the bridge receives it, sealed;
    returns its id. An address that is not exactly its own normal form (a tail added, another
    writing, none at all) raises ``ValueError``: the hook refuses (second review of PR2)."""
    link = exact_link(url)
    if link is None:
        raise ValueError("adresse hors de sa forme normale")
    handshake = uuid.uuid4().hex
    journal.append(
        actor="interface",
        event="DECISION",
        request_id=_request_id(LINK_REQUEST_PREFIX, session_id),
        payload=seal(
            digester,
            {
                "source": HOOK_SOURCE,
                "type": REQUESTED,
                "id": handshake,
                "session_id": session_id,
                "prompt_id": prompt_id_of(prompt_id),
                "tool_use_id": tool_use_id[:MAX_ID_CHARS] if isinstance(tool_use_id, str) else "",
                "lien": link_digest(digester, link),
                "digest_key_id": digester.key_id,
            },
        ),
    )
    return handshake


def find_link_handshake(
    journal: AuditJournal,
    digester: Digester,
    link: str,
    consumed: Container[str] = (),
    *,
    session: str | None = None,
) -> Handshake | None:
    """The latest sealed, unused handshake of ``link`` (in normal form), of ``session`` when
    given. Unbound, ``AmbiguousHandshake`` when two sessions have one (as ``find_handshake``)."""
    prefix = (
        LINK_REQUEST_PREFIX
        if session is None
        else f"{LINK_REQUEST_PREFIX}{session_id_of(session)}:"
    )
    chosen: Handshake | None = None
    for payload in reversed(entries(journal, prefix, actor="interface", event="DECISION")):
        if payload.get("type") != REQUESTED or not sealed(digester, payload):
            continue
        fields = [payload.get(name) for name in ("id", "session_id", "prompt_id", "tool_use_id")]
        digest = payload.get("lien")
        if not all(isinstance(value, str) for value in [*fields, digest]):
            continue
        found = Handshake(*(str(value) for value in fields), digest=str(digest))
        if found.id in consumed or (session is not None and found.session_id != session):
            continue
        if not digester.matches(DRAFT_DOMAIN, {"lien": link}, found.digest):
            continue
        if session is not None:
            return found
        if chosen is None:
            chosen = found
        elif found.session_id != chosen.session_id:
            raise AmbiguousHandshake("lien demandé par deux sessions")
    return chosen


def consumed_link_handshakes(journal: AuditJournal, session: str | None = None) -> frozenset[str]:
    """The handshakes the bridge's link checks already cite: each serves once."""
    prefix = (
        LINK_CHECK_PREFIX if session is None else f"{LINK_CHECK_PREFIX}{session_id_of(session)}:"
    )
    found = entries(journal, prefix, actor="interface", event="DECISION")
    return frozenset(str(p["poignee"]) for p in found if isinstance(p.get("poignee"), str))


def record_link_check(
    journal: AuditJournal, digester: Digester, handshake: Handshake, *, given: bool, source: str
) -> dict[str, Any]:
    """The bridge's check of a link, sealed: its session, prompt, call, handshake, the
    handshake's digest and whether the user gave the address; never the address."""
    payload = seal(
        digester,
        {
            "source": source,
            "type": CHECKED,
            "session_id": handshake.session_id,
            "prompt_id": handshake.prompt_id,
            "tool_use_id": handshake.tool_use_id,
            "poignee": handshake.id,
            "lien": handshake.digest,
            "digest_key_id": digester.key_id,
            "donne_par_l_utilisateur": given,
        },
    )
    journal.append(
        actor="interface",
        event="DECISION",
        request_id=_request_id(LINK_CHECK_PREFIX, handshake.session_id),
        payload=payload,
    )
    return payload


def user_gave(journal: AuditJournal, session_id: str, digester: Digester, link: str) -> bool:
    """Whether a sealed message of the user in this session holds ``link`` (in normal form);
    a malformed or unsealed entry proves nothing."""
    prefix = f"{MESSAGE_PREFIX}{session_id_of(session_id)}:"
    for payload in entries(journal, prefix, actor="interface", event="DECISION"):
        if payload.get("type") != "message_utilisateur" or payload.get("session_id") != session_id:
            continue
        digests = payload.get("liens")
        if not sealed(digester, payload) or not isinstance(digests, list):
            continue
        if any(
            isinstance(digest, str) and digester.matches(LINK_DOMAIN, link, digest)
            for digest in digests
        ):
            return True
    return False


__all__ = [
    "CHECKED",
    "LINK_CHECK_PREFIX",
    "LINK_REQUEST_PREFIX",
    "REQUESTED",
    "consumed_link_handshakes",
    "find_link_handshake",
    "link_digest",
    "record_link_check",
    "record_link_request",
    "user_gave",
]
