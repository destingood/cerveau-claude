"""offres reads only an address the user gave (ADR-080, review of PR2): the link mode was an
exfiltration channel, since a trapped offer could make the model write facts of the profile into
an address of its own and have it fetched.

- The bridge reads a link only through the hook's handshake (bound to its session, as
  ``verifier``) and a message of that session that holds the address (``user-link`` digests).
- The orchestrator reads it only if the request's own text holds it.
- Any other path (a scope without proof) refuses ``lien``; ``coller`` is unaffected.

Every refusal comes before any network call: the fake reader records what it is asked."""

from __future__ import annotations

import asyncio
import json
import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from langchain_core.tools import ToolException

from core.audit.chain import AuditJournal
from core.emploi.profile import PROFILE_PATH
from core.mcp.adapter import McpPlugin
from core.verification import user_links, user_said
from core.verification.links import NOT_GIVEN_REFUSAL, exact_link
from interfaces.mcp_server.server import LINK_AMBIGUOUS, LINK_NO_HANDSHAKE, Bridge
from plugins.emploi.offers import OFFERS_FILE
from plugins.emploi.server import build_server as emploi_server
from plugins.emploi.tests.test_emploi_offers import Pages
from tests.conftest import REPO_ROOT
from tests.emploi_offers import OFFER
from tests.test_mcp_adapter import entries, make_scope
from tests.test_mcp_bridge import KEYED, SESSION, call, content

PLUGIN = REPO_ROOT / "plugins" / "emploi"
EXAMPLE = REPO_ROOT / "domain_packs" / "emploi" / "exemples" / "profil.exemple.yaml"
LINK = "https://emplois.fictive.example/offres/42"
ELSEWHERE = "5e55a0e2-0000-4000-8000-0000000000ff"

__all__ = ["LINK", "OFFER", "Pages"]


@pytest.fixture
def home(tmp_path: Path) -> Path:
    shutil.copytree(REPO_ROOT / "config", tmp_path / "config")
    (tmp_path / PROFILE_PATH).parent.mkdir(parents=True)
    shutil.copy(EXAMPLE, tmp_path / PROFILE_PATH)
    return tmp_path


def bridge(home: Path, pages: Pages) -> Bridge:
    return Bridge(
        journal=AuditJournal(home / "audit" / "journal.jsonl"),
        targets={"emploi": emploi_server(home, home / "config", fetcher=pages)},
        digester=KEYED,
    )


def said(session: Bridge, text: str, who: str = SESSION, prompt_id: str = "p1") -> None:
    """A message of the user, as record_prompt journals it."""
    user_said.record_prompt(session.log, KEYED, who, prompt_id, text)


def asked(session: Bridge, url: str, who: str = SESSION) -> None:
    """The handshake guard_bridge journals before an offres link call."""
    user_links.record_link_request(session.log, KEYED, who, "p1", "toolu_1", url)


def link(session: Bridge, url: str) -> Any:
    arguments = {"domaine": "emploi", "outil": "offres", "arguments": {"mode": "lien", "url": url}}
    return call(session, "appeler", arguments)


def refused(result: Any) -> str:
    assert result.is_error
    return " ".join(getattr(block, "text", "") for block in result.content)


def statuses(session: Bridge) -> list[str]:
    lines = session.log.path.read_text(encoding="utf-8").splitlines()
    found = [session.log.read_payload(json.loads(line)["payload_ref"]) for line in lines]
    return [str(p["status"]) for p in found if isinstance(p, dict) and "status" in p]


# --- the bridge ---------------------------------------------------------------------------------


def test_a_link_the_user_gave_is_read(home: Path) -> None:
    pages = Pages({LINK: OFFER})
    session = bridge(home, pages)
    said(session, "Lis cette offre : HTTPS://Emplois.Fictive.example:443/offres/42.")
    asked(session, LINK)
    offer = content(link(session, LINK))["resultat"]["offre"]
    assert offer["source"] == "lien" and pages.asked == [LINK]
    assert session.session_id == SESSION  # bound, as by a verification
    assert statuses(session)[-1] == "ok"


@pytest.mark.parametrize(
    "url",
    [
        f"{LINK}?nom=Camille",  # a fact of the profile in the query
        "https://camille.fictive.example/offres/42",  # in the host
        "https://emplois.fictive.example/offres/42/Camille",  # in the path
    ],
)
def test_an_address_the_model_rewrote_is_refused_before_any_request(home: Path, url: str) -> None:
    """The exfiltration of finding 2: the handshake is there, the address is not the user's."""
    pages = Pages({url: OFFER})
    session = bridge(home, pages)
    said(session, f"Lis cette offre : {LINK}")
    asked(session, url)
    assert NOT_GIVEN_REFUSAL in refused(link(session, url))
    assert pages.asked == [] and not (home / OFFERS_FILE).exists()
    assert statuses(session)[-1] == "lien_non_donne"
    assert "Camille" not in session.log.path.read_text(encoding="utf-8")


def test_without_a_handshake_a_link_is_refused(home: Path) -> None:
    pages = Pages({LINK: OFFER})
    session = bridge(home, pages)
    said(session, f"Lis cette offre : {LINK}")
    assert LINK_NO_HANDSHAKE in refused(link(session, LINK))
    assert pages.asked == [] and statuses(session) == ["lien_non_donne"]
    assert session.session_id is None  # nothing to bind to


def test_an_address_without_normal_form_is_refused(home: Path) -> None:
    session = bridge(home, Pages())
    assert NOT_GIVEN_REFUSAL in refused(link(session, "https://jeanne@emplois.fictive.example/"))
    arguments = {"domaine": "emploi", "outil": "offres", "arguments": {"mode": "lien", "url": 3}}
    assert NOT_GIVEN_REFUSAL in refused(call(session, "appeler", arguments))


def test_a_handshake_serves_once(home: Path) -> None:
    pages = Pages({LINK: OFFER})
    session = bridge(home, pages)
    said(session, f"Lis {LINK}")
    asked(session, LINK)
    content(link(session, LINK))
    assert LINK_NO_HANDSHAKE in refused(link(session, LINK))  # no new handshake: refused
    assert pages.asked == [LINK]


def test_a_bound_bridge_reads_its_own_session_only(home: Path) -> None:
    """The address in another session's message proves nothing here, nor its handshake."""
    first = "https://autre.fictive.example/1"
    pages = Pages({LINK: OFFER, first: OFFER})
    session = bridge(home, pages)
    said(session, f"Bonjour, lis {first}")
    asked(session, first)
    content(link(session, first))  # binds the bridge to SESSION
    assert session.session_id == SESSION
    said(session, f"Lis {LINK}", who=ELSEWHERE)
    asked(session, LINK, who=ELSEWHERE)
    assert LINK_NO_HANDSHAKE in refused(link(session, LINK))
    asked(session, LINK)  # this session's handshake, but its messages do not hold the address
    assert NOT_GIVEN_REFUSAL in refused(link(session, LINK))
    assert pages.asked == ["https://autre.fictive.example/1"]


def test_an_unbound_bridge_refuses_a_link_two_sessions_asked(home: Path) -> None:
    pages = Pages({LINK: OFFER})
    session = bridge(home, pages)
    said(session, f"Lis {LINK}")
    said(session, f"Lis {LINK}", who=ELSEWHERE)
    asked(session, LINK)
    asked(session, LINK, who=ELSEWHERE)
    assert LINK_AMBIGUOUS in refused(link(session, LINK))
    assert pages.asked == [] and session.session_id is None


def test_a_pasted_offer_needs_no_proof(home: Path) -> None:
    session = bridge(home, Pages())
    arguments = {
        "domaine": "emploi",
        "outil": "offres",
        "arguments": {"mode": "coller", "texte": OFFER},
    }
    assert content(call(session, "appeler", arguments))["resultat"]["offre"]["source"] == "coller"


# --- the adapter: any path without proof --------------------------------------------------------


def _adapter_call(home: Path, arguments: dict[str, Any], **scope_fields: Any) -> Any:
    scope = replace(make_scope(home), domain="emploi", **scope_fields)
    pages = Pages({LINK: OFFER, f"{LINK}.": OFFER})
    server = emploi_server(home, home / "config", fetcher=pages)

    async def go() -> Any:
        async with McpPlugin(PLUGIN, scope, target=server) as plugin:
            offres = next(tool for tool in plugin.manifest.tools if tool.name == "offres")
            return await plugin.call(offres, arguments)

    try:
        return asyncio.run(go()), entries(scope), pages
    except ToolException as exc:
        return exc, entries(scope), pages


@pytest.mark.parametrize("links", [None, frozenset(), frozenset({"https://autre.example/1"})])
def test_the_adapter_refuses_a_link_without_proof_before_the_call(
    home: Path, links: frozenset[str] | None
) -> None:
    error, journaled, pages = _adapter_call(home, {"mode": "lien", "url": LINK}, user_links=links)
    assert isinstance(error, ToolException) and NOT_GIVEN_REFUSAL in str(error)
    assert [e["payload"]["status"] for e in journaled] == ["lien_non_donne"]
    assert pages.asked == []


def test_the_adapter_lets_a_proved_link_and_a_paste_through(home: Path) -> None:
    (_, result), _, pages = _adapter_call(
        home, {"mode": "lien", "url": LINK}, user_links=frozenset({LINK})
    )
    assert result["offre"]["source"] == "lien" and pages.asked == [LINK]
    (_, pasted), _, _ = _adapter_call(home, {"mode": "coller", "texte": "Vendeur fictif"})
    assert pasted["offre"]["source"] == "coller"


TAILS = [
    f"{LINK}.,",
    f"{LINK} ",
    f"{LINK}.",
    f"{LINK}…»!?",
    "HTTPS://Emplois.fictive.example/offres/42",
]


@pytest.mark.parametrize("url", TAILS)
def test_the_adapter_refuses_a_tail_on_a_proved_link(home: Path, url: str) -> None:
    """Second review of PR2 (HIGH): the fetcher sends what it is given; a tail the model adds to
    an address the user gave would reach the server. Only the exact normal form passes."""
    error, journaled, pages = _adapter_call(
        home, {"mode": "lien", "url": url}, user_links=frozenset({LINK})
    )
    assert isinstance(error, ToolException) and NOT_GIVEN_REFUSAL in str(error)
    assert [e["payload"]["status"] for e in journaled] == ["lien_non_donne"]
    assert pages.asked == []


@pytest.mark.parametrize("url", TAILS)
def test_the_bridge_refuses_a_tail_on_a_link_the_user_gave(home: Path, url: str) -> None:
    pages = Pages({LINK: OFFER, url: OFFER})
    session = bridge(home, pages)
    said(session, f"Lis cette offre : {LINK}.")
    asked(session, LINK)  # even with a handshake of the address the user gave,
    if exact_link(url) is not None:
        asked(session, url)  # and of the other one when the hook could journal it
    assert NOT_GIVEN_REFUSAL in refused(link(session, url))
    assert pages.asked == [] and statuses(session) == ["lien_non_donne"]


def test_the_plugin_fetches_the_exact_normal_form_only(home: Path) -> None:
    """Behind any check, the plugin itself reads only an address that is its own normal form,
    and reads exactly that: never a raw argument with a space or another writing."""
    pages = Pages({LINK: OFFER})
    server = emploi_server(home, home / "config", fetcher=pages)

    async def go(url: str) -> Any:
        from mcp import Client

        async with Client(server) as client:
            return await client.call_tool("offres", {"mode": "lien", "url": url})

    for url in (f"{LINK} ", "https://Emplois.fictive.example/offres/42", f"{LINK}#a b"):
        result = asyncio.run(go(url))
        assert result.is_error and "forme normale" in result.content[0].text  # type: ignore[union-attr]
    assert pages.asked == []
    assert not asyncio.run(go(LINK)).is_error and pages.asked == [LINK]


def test_a_denied_site_is_refused_as_such_first(home: Path) -> None:
    """The site's terms come first (ADR-080): « site exclu », even for an address the user gave."""
    url = "https://www.linkedin.com/jobs/view/1"
    error, journaled, _ = _adapter_call(home, {"mode": "lien", "url": url}, user_links=None)
    assert "site exclu" in str(error)
    assert [e["payload"]["status"] for e in journaled] == ["site_exclu"]
