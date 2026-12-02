"""The addresses the user writes, the only ones ``offres`` may read (ADR-080, review of PR2).

A call of ``offres`` in ``lien`` mode makes a GET to the address the model passes. A trapped
offer could make the model put facts of the profile into an address of its own choosing; the
journal would keep only a digest of it. So an address is read only if the user wrote it
himself: in the usage folder, in one of his messages of the session, which the
``UserPromptSubmit`` hook journals as keyed ``user-link`` digests (``core.verification.user_said``);
in the orchestrator, in the request's own text. Anywhere else, ``lien`` is refused.

Both sides compare addresses in one normal form (``normalise_link``): the scheme and the host in
lower case, the host in IDNA (ASCII), the default port dropped, the punctuation that closes a
sentence stripped from the end. The path, the query and the fragment are kept as written. An
address with credentials (``user@host``), a backslash, a scheme other than ``http`` or
``https``, or a host that IDNA cannot encode has no normal form, and is never read.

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
    "lue (ADR-080) ; demande-lui de coller le texte de l'offre (mode coller)"
)
_CANDIDATE = re.compile(r"(?i)\bhttps?://[^\s<>\"«»]+")
_TRAILING = ".,;:!?)]}'\"»›…"


def normalise_link(raw: str) -> str | None:
    """The normal form of an address (see the module docstring), or ``None`` when it has none."""
    text = raw.strip().rstrip(_TRAILING)
    if not text or len(text) > MAX_LINK_CHARS or "\\" in text:
        return None
    try:
        parts = urlsplit(text)
        port = parts.port
        host = (parts.hostname or "").encode("idna").decode("ascii")
    except (ValueError, UnicodeError):  # a bad port, a label IDNA refuses
        return None
    scheme = parts.scheme.lower()
    if scheme not in DEFAULT_PORTS or not host or "@" in parts.netloc:
        return None
    name = f"[{host}]" if ":" in host else host
    netloc = name if port in (None, DEFAULT_PORTS[scheme]) else f"{name}:{port}"
    return urlunsplit((scheme, netloc, parts.path, parts.query, parts.fragment))


def message_links(text: str) -> list[str]:
    """The addresses of a message, normalised, each once, in order (``MAX_LINKS`` at most)."""
    found = (normalise_link(match.group(0)) for match in _CANDIDATE.finditer(text))
    return list(dict.fromkeys(link for link in found if link is not None))[:MAX_LINKS]


def link_given(url: object, links: frozenset[str] | None) -> bool:
    """``url`` is, in normal form, one of ``links``; ``None`` (no proof at all) gives nothing."""
    if links is None or not isinstance(url, str):
        return False
    link = normalise_link(url)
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
    "link_call",
    "link_given",
    "message_links",
    "normalise_link",
]
