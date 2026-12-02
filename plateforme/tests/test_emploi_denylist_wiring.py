"""The emploi domain's denied sites, wired end to end (ADR-080): the MCP adapter and the bridge
refuse a denied link before the call, so the plugin is never even asked; an allowed call passes."""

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
from core.config import load_config
from core.emploi.profile import PROFILE_PATH
from core.mcp.adapter import McpPlugin
from core.net.denylist import DENIED_REFUSAL
from core.verification import user_links, user_said
from interfaces.mcp_server.server import Bridge
from plugins.emploi.offers import OFFERS_FILE
from plugins.emploi.server import build_server as emploi_server
from tests.conftest import REPO_ROOT
from tests.test_mcp_adapter import digest, entries, make_scope
from tests.test_mcp_bridge import KEYED, SESSION, call, content

PLUGIN = REPO_ROOT / "plugins" / "emploi"
EXAMPLE = REPO_ROOT / "domain_packs" / "emploi" / "exemples" / "profil.exemple.yaml"
LINKEDIN = "https://www.linkedin.com/jobs/view/4242"
DENIED = load_config(REPO_ROOT / "config").data_sources.web_denylist("emploi")


class NeverAsked:
    def __call__(self, denylist: frozenset[str]) -> Any:
        raise AssertionError("no reader may be made for a denied link")


@pytest.fixture
def home(tmp_path: Path) -> Path:
    shutil.copytree(REPO_ROOT / "config", tmp_path / "config")
    (tmp_path / PROFILE_PATH).parent.mkdir(parents=True)
    shutil.copy(EXAMPLE, tmp_path / PROFILE_PATH)
    return tmp_path


def test_the_adapter_refuses_a_denied_link_before_the_call(home: Path) -> None:
    scope = replace(make_scope(home), domain="emploi", web_denylist=DENIED)
    server = emploi_server(home, home / "config", fetcher=NeverAsked())

    async def go() -> None:
        async with McpPlugin(PLUGIN, scope, target=server) as plugin:
            offres = next(tool for tool in plugin.manifest.tools if tool.name == "offres")
            await plugin.call(offres, {"mode": "lien", "url": LINKEDIN})

    with pytest.raises(ToolException, match="ADR-080"):
        asyncio.run(go())
    [entry] = entries(scope)
    assert entry["payload"]["status"] == "site_exclu"
    assert entry["payload"]["error"] == DENIED_REFUSAL
    assert entry["payload"]["arguments"]["url"] == digest(LINKEDIN)  # a digest, never the link
    assert scope.budget.tool_calls == 0  # never sent, never counted
    assert not (home / OFFERS_FILE).exists()


def test_the_adapter_lets_a_paste_and_an_allowed_link_through(home: Path) -> None:
    scope = replace(make_scope(home), domain="emploi", web_denylist=DENIED)
    server = emploi_server(home, home / "config", fetcher=NeverAsked())

    async def go() -> dict[str, Any]:
        async with McpPlugin(PLUGIN, scope, target=server) as plugin:
            offres = next(tool for tool in plugin.manifest.tools if tool.name == "offres")
            _, result = await plugin.call(offres, {"mode": "coller", "texte": "Vendeur fictif"})
            return result

    assert asyncio.run(go())["offre"]["nature"] == "donnees_externes"
    assert [entry["payload"]["status"] for entry in entries(scope)] == ["en_cours", "ok"]


def test_the_bridge_refuses_a_denied_link_and_marks_an_offer_as_external(
    home: Path, tmp_path: Path
) -> None:
    session = Bridge(
        journal=AuditJournal(tmp_path / "audit" / "journal.jsonl"),
        targets={"emploi": emploi_server(home, home / "config", fetcher=NeverAsked())},
        digester=KEYED,
    )
    # Review of PR2: the bridge reads a link only once the user gave it (his message, and the
    # hook's handshake); given, the denied site is still refused by the adapter.
    user_said.record_prompt(session.log, KEYED, SESSION, "p1", f"Lis {LINKEDIN}")
    user_links.record_link_request(session.log, KEYED, SESSION, "p1", "toolu_1", LINKEDIN)
    refused = call(
        session,
        "appeler",
        {"domaine": "emploi", "outil": "offres", "arguments": {"mode": "lien", "url": LINKEDIN}},
    )
    assert refused.is_error
    assert "ADR-080" in " ".join(getattr(block, "text", "") for block in refused.content)
    journal = session.journal
    payloads = [
        journal.read_payload(json.loads(line)["payload_ref"])
        for line in journal.path.read_text(encoding="utf-8").splitlines()
    ]
    assert "site_exclu" in [payload.get("status") for payload in payloads]  # by the adapter
    pasted = content(
        call(
            session,
            "appeler",
            {
                "domaine": "emploi",
                "outil": "offres",
                "arguments": {"mode": "coller", "texte": "Vendeur fictif"},
            },
        )
    )
    assert pasted["nature"] == "donnees_externes"  # openWorldHint: external data (R5)
