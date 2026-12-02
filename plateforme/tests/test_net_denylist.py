"""Sites a domain never reads (ADR-080): entries, matching, and the fetcher that refuses a denied
host on every hop before any DNS query or request."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from hypothesis import given
from hypothesis import strategies as st
from langchain_core.tools import ToolException
from mcp import Client

from core.config import load_config
from core.mcp.adapter import McpPlugin
from core.net.allowlist import HostError
from core.net.denylist import (
    ALWAYS_DENIED,
    DENIED_REFUSAL,
    host_denied,
    named_always_denied,
    normalise_entry,
    normalise_list,
    url_denied,
    url_refused,
)
from core.net.guard import FetchError
from plugins.web_research.fetcher import WebReader
from plugins.web_research.search import Hit
from plugins.web_research.server import build_server
from tests.conftest import REPO_ROOT
from tests.net_doubles import PUBLIC_V4, FakeDns, FakeWeb
from tests.test_mcp_adapter import digest, entries, make_scope, session, spec

DENIED = normalise_list(["linkedin", "Indeed", "lnkd.in", "apec.fr"])
LABEL = st.from_regex(r"[a-z]([a-z0-9-]{0,10}[a-z0-9])?", fullmatch=True)
ARTICLE = (
    "<html><head><title>Offre</title></head><body><article><p>Une offre d'emploi de "
    "démonstration, assez longue pour que l'extracteur la garde en entier, avec ses missions "
    "et son profil recherché.</p></article></body></html>"
)


@pytest.mark.parametrize(
    ("raw", "entry"),
    [
        ("Indeed", "indeed"),
        (" linkedin ", "linkedin"),
        ("APEC.fr.", "apec.fr"),
        ("lnkd.in", "lnkd.in"),
    ],
)
def test_entries_are_a_name_or_a_label(raw: str, entry: str) -> None:
    assert normalise_entry(raw) == entry


@pytest.mark.parametrize(
    "raw", ["*.indeed.com", "-indeed", "indeed-", "1234", "", "a b", "10.0.0.1"]
)
def test_other_entries_are_refused(raw: str) -> None:
    with pytest.raises(HostError):
        normalise_entry(raw)


@pytest.mark.parametrize(
    "host",
    [
        "linkedin.com",
        "www.linkedin.com",
        "fr.linkedin.com.",
        "LinkedIn.COM",
        "linkedin.fr",
        "indeed.fr",
        "fr.indeed.com",
        "indeed.co.uk",
        "lnkd.in",
        "x.lnkd.in",
        "apec.fr",
        "candidat.apec.fr",
        "linkedin.com.example.net",  # a look-alike that carries the label: denied too
        "xn--lnkedin-rog.com",  # « lіnkedin » with a Cyrillic « і »
        "lіnkedin.com",  # the same, given in Unicode
        "xn--lnkedn-p9ae.com",  # « lınkedın » with dotless « ı »: read as Latin « i »
    ],
)
def test_denied_hosts(host: str) -> None:
    assert host_denied(host, DENIED)


@pytest.mark.parametrize(
    "host",
    [
        "notindeed.com",
        "linkedin-jobs.example",
        "apec.fr.example.org",
        "exemple-apec.fr",
        "in.example.org",
        "offres.example.org",
        "xn--strae-oqa.de",
        "xn--zz.example.org",  # not valid punycode: read as it is
    ],
)
def test_other_hosts_are_not_denied(host: str) -> None:
    assert not host_denied(host, DENIED)


@pytest.mark.parametrize(
    "host", ["10.0.0.1", "93.184.215.14", "[2606:2800:220:1::]", "localhost", "a..b", ""]
)
def test_what_is_not_a_dns_name_is_denied(host: str) -> None:
    """Nothing shows that an address or a malformed name is not a denied site: refused."""
    assert host_denied(host, DENIED)


@pytest.mark.parametrize(
    ("url", "denied"),
    [
        ("https://www.linkedin.com/jobs/view/1", True),
        ("http://fr.indeed.com/voir-emploi?jk=1", True),
        ("https://93.184.215.14/offre", True),
        ("https://[2606:2800:220:1::]/offre", True),
        ("https://ｌｉｎｋｅｄｉｎ.com/", True),  # not a valid IDNA name for httpx
        ("https://offres.example.org/1", False),
        ("not a url", True),
        ("https://", True),
    ],
)
def test_urls_are_parsed_as_the_fetcher_parses_them(url: str, denied: bool) -> None:
    assert url_denied(url, DENIED) is denied


@given(LABEL, st.sampled_from(["com", "fr", "co.uk", "de"]))
def test_a_label_entry_denies_every_host_that_carries_it(sub: str, tld: str) -> None:
    assert host_denied(f"{sub}.indeed.{tld}", DENIED)
    assert host_denied(f"indeed.{tld}", DENIED)


@given(LABEL)
def test_a_name_entry_denies_its_subdomains_only(sub: str) -> None:
    assert host_denied(f"{sub}.apec.fr", DENIED)
    assert not host_denied(f"apec.fr.{sub}.example", DENIED) or sub in {"linkedin", "indeed"}


def _reader(web: FakeWeb, dns: FakeDns, denylist: frozenset[str] | None) -> WebReader:
    return WebReader(
        resolver=dns,
        transport=httpx.MockTransport(web),
        clock=lambda: datetime(2026, 12, 2, tzinfo=UTC),
        denylist=denylist,
    )


def _read(reader: WebReader, url: str) -> str:
    return asyncio.run(reader.read(url)).text


def test_a_denied_link_is_refused_before_any_dns_query_or_request() -> None:
    web, dns = FakeWeb(), FakeDns({"www.linkedin.com": [PUBLIC_V4]})
    with pytest.raises(FetchError, match="ADR-080"):
        _read(_reader(web, dns, DENIED), "https://www.linkedin.com/jobs/view/1")
    assert dns.queries == [] and web.requests == []


def test_a_redirection_to_a_denied_host_is_refused_before_it_is_followed() -> None:
    web = FakeWeb()
    web.page("offres.example.org", "/robots.txt", "", status=404)
    web.redirect("offres.example.org", "/1", "https://lnkd.in/abc")
    dns = FakeDns({"offres.example.org": [PUBLIC_V4], "lnkd.in": [PUBLIC_V4]})
    with pytest.raises(FetchError, match="ADR-080"):
        _read(_reader(web, dns, DENIED), "https://offres.example.org/1")
    assert "lnkd.in" not in dns.queries
    assert {request.headers["host"] for request in web.requests} == {"offres.example.org"}


def test_a_robots_txt_redirected_to_a_denied_host_is_not_fetched() -> None:
    """robots.txt goes through the same hops: one sent to a denied host denies the page."""
    web = FakeWeb()
    web.redirect("offres.example.org", "/robots.txt", "https://fr.indeed.com/robots.txt")
    web.page("offres.example.org", "/1", ARTICLE)
    dns = FakeDns({"offres.example.org": [PUBLIC_V4], "fr.indeed.com": [PUBLIC_V4]})
    with pytest.raises(FetchError, match=r"robots\.txt"):
        _read(_reader(web, dns, DENIED), "https://offres.example.org/1")
    assert "fr.indeed.com" not in dns.queries


def test_a_host_off_the_list_is_read_as_before() -> None:
    web = FakeWeb()
    web.page("offres.example.org", "/robots.txt", "", status=404)
    web.page("offres.example.org", "/1", ARTICLE)
    dns = FakeDns({"offres.example.org": [PUBLIC_V4]})
    assert "profil recherché" in _read(_reader(web, dns, DENIED), "https://offres.example.org/1")
    assert "profil recherché" in _read(_reader(web, dns, None), "https://offres.example.org/1")


def test_the_refusal_says_what_to_do_and_names_no_host() -> None:
    assert "coller le texte" in DENIED_REFUSAL
    assert "linkedin" not in DENIED_REFUSAL.lower()


# --- LinkedIn and Indeed in every domain; proxies and mirrors for emploi (review of PR2) ---------

EMPLOI = load_config(REPO_ROOT / "config").data_sources.web_denylist("emploi") or frozenset()


@pytest.mark.parametrize(
    "url",
    [
        "https://www-linkedin-com.translate.goog/jobs/view/1?_x_tr_sl=en",
        "https://web.archive.org/web/2026/https://www.linkedin.com/jobs/view/1",
        "https://archive.org/details/offre",
        "https://archive.ph/AbCdE",
        "https://media.licdn.com/dms/image/1",
    ],
)
def test_proxies_and_mirrors_of_denied_sites_are_denied_for_emploi(url: str) -> None:
    """A proxy or a mirror would read a denied site for us: denied like the site itself."""
    assert url_denied(url, EMPLOI)


@pytest.mark.parametrize(
    ("url", "named"),
    [
        ("https://www.linkedin.com/in/x", True),
        ("https://xn--lnkedin-rog.com/jobs/1", True),  # « lіnkedin », Cyrillic « і »
        ("https://indeed.co.uk/viewjob", True),
        ("https://offres.example.org/1", False),
        ("http://169.254.169.254/latest/meta-data/", False),  # left to the anti-SSRF guard
        ("not a url", False),
    ],
)
def test_without_a_list_only_the_names_of_linkedin_and_indeed_are_denied(
    url: str, named: bool
) -> None:
    """Without a domain's list, an address or an unreadable URL keeps the guard's refusal."""
    assert named_always_denied(url) is named
    assert url_refused(url, None) is named
    assert url_refused(url, frozenset({"apec.fr"})) is (named or "example.org" not in url)


@pytest.mark.parametrize(
    "url",
    ["https://www.linkedin.com/in/x", "https://lnkd.in/abc", "https://fr.indeed.com/viewjob"],
)
def test_the_reader_refuses_linkedin_and_indeed_without_any_list(url: str) -> None:
    """R15, the user's decision: a reader with no list still never asks them (no DNS query)."""
    web, dns = FakeWeb(), FakeDns({httpx.URL(url).host: [PUBLIC_V4]})
    with pytest.raises(FetchError, match="ADR-080"):
        _read(_reader(web, dns, None), url)
    assert dns.queries == [] and web.requests == []


def test_the_adapter_refuses_linkedin_in_a_domain_without_a_list(tmp_path: Path) -> None:
    """generaliste has no denylist: web_read of LinkedIn is refused all the same, never sent."""
    scope = make_scope(tmp_path)
    assert scope.domain == "generaliste" and scope.web_denylist is None
    url = "https://www.linkedin.com/jobs/view/1"

    async def go(plugin: McpPlugin) -> Any:
        return await plugin.call(spec(plugin, "web_read"), {"url": url})

    with pytest.raises(ToolException, match="ADR-080"):
        session(scope, go)
    [entry] = entries(scope)
    assert entry["payload"]["status"] == "site_exclu"
    assert entry["payload"]["arguments"] == {"url": digest(url)}
    assert scope.budget.tool_calls == 0  # never sent, never counted


class Provider:
    name = "fake"

    async def search(self, query: str, count: int) -> list[Hit]:
        return [
            Hit("Offre", "https://www.linkedin.com/jobs/view/1", "a"),
            Hit("Offre", "https://fr.indeed.com/viewjob?jk=1", "b"),
            Hit("Offre", "https://offres.example.org/1", "c"),
        ]


def test_web_search_never_returns_linkedin_or_indeed() -> None:
    """The search server drops them in every domain, with or without a list of hosts."""

    async def go() -> Any:
        async with Client(build_server(Provider(), _reader(FakeWeb(), FakeDns({}), None))) as c:
            return await c.call_tool("web_search", {"query": "vendeur"})

    result = asyncio.run(go())
    assert not result.is_error and result.structured_content is not None
    urls = [hit["url"] for hit in result.structured_content["results"]]
    assert urls == ["https://offres.example.org/1"]
    assert {"linkedin", "lnkd.in", "indeed"} == ALWAYS_DENIED
