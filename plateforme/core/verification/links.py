"""The addresses the user writes, the only ones ``offres`` may read (ADR-080, review of PR2).

A call of ``offres`` in ``lien`` mode makes a GET to the address the model passes. A trapped
offer could make the model put facts of the profile into an address of its own choosing; the
journal would keep only a digest of it. So an address is read only if the user wrote it
himself: in the usage folder, in one of his messages of the session, which the
``UserPromptSubmit`` hook journals as keyed ``user-link`` digests (``core.verification.user_said``);
in the orchestrator, in the request's own text. Anywhere else, ``lien`` is refused.

Addresses are compared in one normal form (``normalise_link``): the scheme and the host in lower
case, the default port dropped; the path, the query and the fragment kept as written. The host
must already be ASCII, as the fetcher (httpx, IDNA 2008) sends it: Python's ``idna`` codec is
IDNA 2003 (« straße » would become « strasse », another host than httpx's « xn--strae-oqa »), so
a non-ASCII host has no normal form. Neither has an address with credentials (``user@host``), a
backslash, a white space, or a scheme other than ``http`` or ``https``: it is never read.

The two sides differ on purpose (second review of PR2). Recording (``message_links``) reads an
address inside a sentence: the punctuation that closes the sentence is stripped before the
normal form. Checking (``exact_link``: the hook, the bridge, the adapter) accepts only an address
already in its exact normal form, and the plugin fetches that form: a tail of punctuation or
spaces the model adds would reach the server, a channel of its own, so it is refused.

Standard library only: the hooks import it with whatever Python runs them.
"""

from __future__ import annotations

import re
from typing import Final
from urllib.parse import urlsplit, urlunsplit

LINK_TOOL: Final = "offres"
LINK_MODE: Final = "lien"
LINK_DOMAIN: Final = "user-link"
MAX_LINKS: Final = 50  # addresses kept per message: beyond, only false refusals
MAX_LINK_CHARS: Final = 2000  # as the ``url`` argument of offres
DEFAULT_PORTS: Final = {"http": 80, "https": 443}
NOT_GIVEN_REFUSAL: Final = (
    "lien refusé : seule une adresse que l'utilisateur a écrite lui-même dans son message est "
    "lue, passée exactement dans sa forme normale (schéma et hôte en minuscules, sans port par "
    "défaut, rien d'ajouté) (ADR-080) ; sinon, demande-lui de coller le texte de l'offre (mode "
    "coller)"
)
_CANDIDATE = re.compile(r"(?i)\bhttps?://[^\s<>\"«»]+")
_TRAILING = ".,;:!?)]}'\"»›…"  # what closes a sentence: stripped when recording only
_LABEL = r"(?!-)[a-z0-9-]{1,63}(?<!-)"
_HOST = re.compile(rf"{_LABEL}(?:\.{_LABEL})*")  # ASCII labels, none empty, no final dot
_IPV6 = re.compile(r"[0-9a-f:.]+")


def normalise_link(raw: str) -> str | None:
    """The normal form of an address (see the module docstring), or ``None`` when it has none.
    Nothing is trimmed: a space or a mark at the end is part of the address."""
    if not raw or len(raw) > MAX_LINK_CHARS or "\\" in raw or any(ch.isspace() for ch in raw):
        return None
    try:
        parts = urlsplit(raw)
        port = parts.port
    except ValueError:  # a bad port, a malformed IPv6 address
        return None
    host = parts.hostname or ""
    pattern = _IPV6 if ":" in host else _HOST
    scheme = parts.scheme.lower()
    if scheme not in DEFAULT_PORTS or "@" in parts.netloc or not pattern.fullmatch(host):
        return None  # a non-ASCII host too: only the fetcher's own ASCII form is read
    name = f"[{host}]" if ":" in host else host
    netloc = name if port in (None, DEFAULT_PORTS[scheme]) else f"{name}:{port}"
    return urlunsplit((scheme, netloc, parts.path, parts.query, parts.fragment))


def exact_link(url: object) -> str | None:
    """``url`` when it is already its own normal form, the only address a check accepts and the
    plugin fetches; ``None`` otherwise (another form, a tail, no normal form)."""
    if not isinstance(url, str):
        return None
    return url if normalise_link(url) == url else None


def message_links(text: str) -> list[str]:
    """The addresses of a message, each without the punctuation that closes its sentence, in
    normal form, each once, in order (``MAX_LINKS`` at most)."""
    found = (normalise_link(m.group(0).rstrip(_TRAILING)) for m in _CANDIDATE.finditer(text))
    return list(dict.fromkeys(link for link in found if link is not None))[:MAX_LINKS]


def link_given(url: object, links: frozenset[str] | None) -> bool:
    """``url``, exactly in normal form, is one of ``links``; ``None`` (no proof) gives nothing."""
    if links is None:
        return False
    link = exact_link(url)
    return link is not None and link in links


def link_call(tool: object, arguments: object) -> str | None:
    """The address an ``offres`` call in ``lien`` mode asks for (``""`` if it gives none), or
    ``None`` for any other call."""
    if tool != LINK_TOOL or not isinstance(arguments, dict):
        return None
    if arguments.get("mode") != LINK_MODE:
        return None
    url = arguments.get("url")
    return url if isinstance(url, str) else ""


__all__ = [
    "DEFAULT_PORTS",
    "LINK_DOMAIN",
    "LINK_MODE",
    "LINK_TOOL",
    "MAX_LINKS",
    "MAX_LINK_CHARS",
    "NOT_GIVEN_REFUSAL",
    "exact_link",
    "link_call",
    "link_given",
    "message_links",
    "normalise_link",
]
