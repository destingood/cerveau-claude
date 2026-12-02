"""Sites a domain never reads, because their terms forbid automated access (ADR-080, R15).

A closed allowlist (``core/net/allowlist.py``, ADR-058) says where a pack may read; a denylist
says where it never does, whatever the user gives. A domain listed in
``config/data_sources.yaml#web_denylists`` opts in: the MCP adapter refuses a call whose ``url``
is denied before the call, and the fetcher of a plugin that receives the list checks every hop
again, redirections and ``robots.txt`` included, before any DNS query or request. The list only
adds refusals: a host it does not name keeps every other check (``guard``, robots.txt).
LinkedIn and Indeed (``ALWAYS_DENIED``) are denied in every domain, listed or not: by the
adapter for a ``url`` argument, by the reader at every hop, and in ``web_search`` results.

An entry is either a DNS name, which denies that host and its subdomains, or a single label,
which denies every host that has that label: ``indeed`` denies ``indeed.fr``, ``fr.indeed.com``
and ``indeed.co.uk``, never ``notindeed.com``. Matching fails closed: an IP address, a host that
is not a DNS name, or a URL that cannot be parsed is denied, since nothing can show it is not a
denied site. A label written in another script that imitates a denied name (« lіnkedin » with a
Cyrillic « і », sent as ``xn--…``) is read as the Latin letters it imitates first, with the
look-alike table of the injection check (``core.guardrails.injection.skeleton``).
"""

from __future__ import annotations

import re
from collections.abc import Iterable

import httpx

from core.guardrails.injection import skeleton
from core.net.allowlist import HostError, normalise_host

# Decision of the user (02/12/2026, R15): never read, in any domain, whatever the configuration
# says. The adapter checks every ``url`` of the tools below against them, the reader every hop,
# and ``web_search`` drops the results on them (review of PR2, ADR-080).
ALWAYS_DENIED = frozenset({"linkedin", "lnkd.in", "indeed"})
# The tools whose ``url`` argument the adapter checks against the list before the call.
URL_TOOLS = frozenset({"web_read", "offres"})
# The tools a domain with a denylist cannot open: their server follows redirections or returns
# search results the adapter never sees, and receives no list (ADR-080).
UNLISTED_TOOLS = frozenset({"web_read", "web_search"})
DENIED_REFUSAL = (
    "site exclu pour ce domaine : ses conditions d'utilisation interdisent la lecture "
    "automatisée (ADR-080) ; coller le texte à la place"
)

_LABEL = re.compile(r"(?!-)[a-z0-9-]{1,63}(?<!-)")
_NOT_LABEL = re.compile(r"[^a-z0-9-]")


def normalise_entry(raw: str) -> str:
    """An entry as compared: a DNS name (``normalise_host``) or a single lower-case label.

    Raises ``HostError`` for anything else: a wildcard, a URL, an IP address, an empty label.
    """
    text = raw.strip().lower()
    if "." not in text:
        if not _LABEL.fullmatch(text) or text.isdigit():
            raise HostError(f"entrée invalide : {raw!r}")
        return text
    return normalise_host(text)


def normalise_list(entries: Iterable[str]) -> frozenset[str]:
    """The entries of a list, each normalised; ``HostError`` on the first invalid one."""
    return frozenset(normalise_entry(entry) for entry in entries)


def _look_alike(label: str) -> str:
    """The Latin reading of an IDNA label (``xn--…``); the label itself otherwise."""
    if not label.startswith("xn--"):
        return label
    try:
        decoded = label[4:].encode("ascii").decode("punycode")
    except UnicodeError:
        return label
    return _NOT_LABEL.sub("", skeleton(decoded).casefold())


def host_denied(host: str, denylist: frozenset[str]) -> bool:
    """True when ``host`` (or its Latin reading) is a denied name, a subdomain of one, or has a
    denied label; also true for anything that is not a DNS name (fails closed)."""
    try:
        name = normalise_host(host)
    except HostError:
        return True
    readings = {name, ".".join(_look_alike(label) for label in name.split("."))}
    for reading in readings:
        labels = reading.split(".")
        suffixes = {".".join(labels[i:]) for i in range(len(labels))}
        if denylist & (suffixes | set(labels)):
            return True
    return False


def url_denied(url: str, denylist: frozenset[str]) -> bool:
    """True when the host of ``url``, parsed as the fetcher parses it (httpx), is denied, or
    when ``url`` has no host that can be checked."""
    try:
        host = httpx.URL(url).raw_host.decode("ascii")
    except (httpx.InvalidURL, TypeError, ValueError):
        return True
    return host_denied(host, denylist)


def named_always_denied(url: str) -> bool:
    """True when the host of ``url`` is a DNS name of LinkedIn or Indeed (look-alikes included).

    Unlike a domain's list, this check does not fail closed: an IP address or a URL it cannot
    read is left to the other checks (``guard``: anti-SSRF, ports), which refuse what they cannot
    read, so that a domain without a list keeps its own refusal messages."""
    try:
        name = normalise_host(httpx.URL(url).raw_host.decode("ascii"))
    except (httpx.InvalidURL, TypeError, ValueError):  # HostError is a ValueError
        return False
    return host_denied(name, ALWAYS_DENIED)


def url_refused(url: str, denylist: frozenset[str] | None) -> bool:
    """Whether ``url`` is denied: by the domain's list (fails closed) with LinkedIn and Indeed
    when it has one, by the names of LinkedIn and Indeed in every case."""
    if denylist is not None and url_denied(url, ALWAYS_DENIED | denylist):
        return True
    return named_always_denied(url)


__all__ = [
    "ALWAYS_DENIED",
    "DENIED_REFUSAL",
    "UNLISTED_TOOLS",
    "URL_TOOLS",
    "host_denied",
    "named_always_denied",
    "normalise_entry",
    "normalise_list",
    "url_denied",
    "url_refused",
]
