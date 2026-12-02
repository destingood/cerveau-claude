"""Web addresses, e-mail addresses and domain names in the body of an application e-mail (review
of PR3, ADR-081).

The body goes to an employer from the user's own mailbox: a link or an address in it would send
the reader somewhere the profile never said (« mon portfolio est sur https://evil.example/cv »,
« répondez à jean.dupont@autre.example »). The model may not write one; the user's own link is
the ``{{identite.lien}}`` variable, filled in on his machine, and his address is the sender.

Read on the NFKC text the checks read (« ｅｖｉｌ．ｅｘａｍｐｌｅ » is « evil.example »), the
variables already set aside:

- a URL scheme: any ``scheme://``, and ``http:``, ``https:``, ``ftp:``, ``mailto:``, ``file:``,
  ``javascript:``, ``xmpp:``, ``callto:``, ``skype:``, ``whatsapp:`` without the slashes;
- ``www.``;
- an ``@`` (the arobase of an address; the variables hold the only allowed ones);
- a domain-like token, ``word.tld`` (a last label of 2 to 24 letters), unless the profile holds
  it as it is (« Node.js », a skill the user wrote). Dots NFKC leaves apart (« 。 », « ․ ») and
  spelled ones (« [.] », « (dot) », « [at] ») are read as the dot and the arobase they stand for.

Not seen: an address spelled out in words (« evil point example »), or cut by spaces
(« evil . example »); nor, in general, a third party named in lower case (ADR-081, T56).
"""

from __future__ import annotations

import re
from collections.abc import Iterable

_SCHEME = re.compile(
    r"[a-z][a-z0-9+.-]*://"
    r"|\b(?:https?|ftp|mailto|file|javascript|xmpp|callto|skype|whatsapp):",
    re.IGNORECASE,
)
_WWW = re.compile(r"\bwww\d{0,3}\.", re.IGNORECASE)
_DOMAIN = re.compile(
    r"(?<![\w.-])[^\W_](?:[\w-]*[^\W_])?(?:\.[^\W_](?:[\w-]*[^\W_])?)*\.[^\W\d_]{2,24}(?![\w-])"
)
# Dots NFKC does not turn into « . »: the ideographic full stop (« 。 », and « ｡ », which NFKC
# makes it), the one dot leader and the small full stop (NFKC makes those « . » already).
_ODD_DOTS = str.maketrans({"。": ".", "․": ".", "﹒": "."})
_SPELLED_DOT = re.compile(r"\s*[\[({]\s*(?:\.|dot|point)\s*[\])}]\s*", re.IGNORECASE)
_SPELLED_AT = re.compile(r"\s*[\[({]\s*(?:@|at|arobase)\s*[\])}]\s*", re.IGNORECASE)


def _folded(text: str) -> str:
    text = _SPELLED_DOT.sub(".", text.translate(_ODD_DOTS))
    return _SPELLED_AT.sub("@", text)


def _domains(text: str) -> set[str]:
    return {match.group(0).casefold() for match in _DOMAIN.finditer(_folded(text))}


def web_mention_problem(text: str, sources: Iterable[str]) -> bool:
    """Whether ``text`` holds a URL, ``www.``, an ``@`` or a domain-like token that ``sources``
    (the profile's texts) do not hold."""
    folded = _folded(text)
    if _SCHEME.search(folded) or _WWW.search(folded) or "@" in folded:
        return True
    allowed = set().union(*(_domains(source) for source in sources))
    return not _domains(folded) <= allowed


__all__ = ["web_mention_problem"]
