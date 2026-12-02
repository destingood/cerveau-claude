"""The hook guard_bridge before an offres link call (ADR-080, review of PR2): a sealed handshake
names the address by its keyed digest, or the call is refused; record_prompt keeps the user's
addresses as keyed ``user-link`` digests. With both, the bridge reads the address the user gave,
and nothing else."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from core.audit import AuditJournal
from core.emploi.profile import PROFILE_PATH
from core.verification import user_links as ul
from interfaces.mcp_server.server import Bridge
from plugins.emploi.server import build_server as emploi_server
from tests.conftest import REPO_ROOT
from tests.hooks.test_hook_bridge import (
    DIGESTER,
    SESSION,
    HeldKey,  # noqa: F401 - used by the keyed_journal fixture
    guard_bridge,
    hook_main,
    invoke,
    journal,  # noqa: F401 - the fixture
    keyed_journal,  # noqa: F401 - the fixture
    kinds,
    prompt,
    record_prompt,
    tool_call,
    written,
)
from tests.test_emploi_user_links import LINK, OFFER, Pages

pytestmark = pytest.mark.hooks
CALL = "mcp__cerveau-plateforme__appeler"


def link_call(url: Any = LINK, mode: str = "lien", outil: str = "offres") -> dict[str, Any]:
    arguments: dict[str, Any] = {"mode": mode}
    if url is not None:
        arguments["url"] = url
    return tool_call(CALL, {"domaine": "emploi", "outil": outil, "arguments": arguments})


def test_a_link_call_journals_its_sealed_handshake(
    keyed_journal: AuditJournal,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
) -> None:
    assert invoke(hook_main(guard_bridge), link_call(), monkeypatch, capsys) == (0, {}, "")
    found = ul.find_link_handshake(keyed_journal, DIGESTER, LINK)
    assert found is not None
    assert (found.session_id, found.prompt_id, found.tool_use_id) == (SESSION, "p1", "toolu_b360")
    assert "fictive" not in written(keyed_journal)  # the address only by its keyed digest


@pytest.mark.parametrize(
    "payload",
    [
        tool_call(CALL, {"domaine": "emploi", "outil": "offres", "arguments": {"mode": "lister"}}),
        tool_call(CALL, {"domaine": "emploi", "outil": "cv_offre", "arguments": {"url": LINK}}),
        tool_call(CALL, {"domaine": "emploi", "outil": "offres"}),
        tool_call(CALL, "pas un objet"),  # type: ignore[arg-type]
    ],
)
def test_other_calls_are_left_as_they_were(
    keyed_journal: AuditJournal,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
    payload: dict[str, Any],
) -> None:
    assert invoke(hook_main(guard_bridge), payload, monkeypatch, capsys) == (0, {}, "")
    assert ul.REQUESTED not in kinds(keyed_journal)


@pytest.mark.parametrize(
    "url", [None, 3, "ftp://emplois.fictive.example/1", "https://a@b.example/"]
)
def test_a_link_call_without_an_address_to_read_is_refused(
    keyed_journal: AuditJournal,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
    url: Any,
) -> None:
    code, _output, err = invoke(hook_main(guard_bridge), link_call(url), monkeypatch, capsys)
    assert code == 2 and "coller le texte" in err
    assert ul.REQUESTED not in kinds(keyed_journal)


@pytest.mark.parametrize(
    "url",
    [
        "HTTPS://Site.Fictive.example:443/Offre/1",  # the user's writing, not the normal form
        "https://site.fictive.example:443/Offre/1",  # the default port
        "https://site.fictive.example/Offre/1 ",
        "https://straße.fictive.example/Offre/1",  # a non-ASCII host
    ],
)
def test_an_address_out_of_its_normal_form_is_refused_with_the_rule(
    keyed_journal: AuditJournal,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
    url: str,
) -> None:
    """Re-check of the second review of PR2: the model is told the rule, so it can pass the
    normal form; neither the address nor its normal form is shown or journaled (R6)."""
    code, output, err = invoke(hook_main(guard_bridge), link_call(url), monkeypatch, capsys)
    assert code == 2 and "forme normale exacte" in err and "minuscules" in err
    assert "journal d'audit impossible" not in err
    assert ul.REQUESTED not in kinds(keyed_journal) and "POLICY" in kinds(keyed_journal)
    shown = f"{output}\n{err}\n{written(keyed_journal)}".casefold()
    for clear in ("site.fictive", "fictive.example", "offre/1", "straße", "xn--"):
        assert clear not in shown


def test_a_link_call_without_the_key_is_refused(
    journal: AuditJournal,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
) -> None:
    code, _output, err = invoke(hook_main(guard_bridge), link_call(), monkeypatch, capsys)
    assert code == 2 and "AuditKeyError" in err


@pytest.fixture
def home(tmp_path: Path) -> Path:
    root = tmp_path / "projet"
    shutil.copytree(REPO_ROOT / "config", root / "config")
    (root / PROFILE_PATH).parent.mkdir(parents=True)
    shutil.copy(REPO_ROOT / "domain_packs/emploi/exemples/profil.exemple.yaml", root / PROFILE_PATH)
    return root


def test_the_whole_way_a_link_the_user_gave_is_read_and_no_other(
    keyed_journal: AuditJournal,  # noqa: F811
    home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
) -> None:
    """The user's message, the hook's handshake, then the bridge: his address is read; one the
    model rewrote to carry a fact of the profile is refused before any request."""
    message = prompt(text=f"Lis cette offre : {LINK.upper().replace('/OFFRES/', '/offres/')}.")
    invoke(record_prompt.main, message, monkeypatch, capsys)
    pages = Pages({LINK: OFFER})
    session = Bridge(
        journal=keyed_journal,
        targets={"emploi": emploi_server(home, home / "config", fetcher=pages)},
        digester=DIGESTER,
    )

    def through(url: str) -> Any:
        assert invoke(hook_main(guard_bridge), link_call(url), monkeypatch, capsys)[0] == 0
        arguments = {"mode": "lien", "url": url}
        return asyncio.run(session.call("emploi", "offres", arguments))

    read = through(LINK)
    assert read["resultat"]["offre"]["source"] == "lien" and pages.asked == [LINK]
    with pytest.raises(Exception, match="seule une adresse que l'utilisateur a écrite"):
        through(f"{LINK}?nom=Camille")
    assert pages.asked == [LINK]  # the second address was never asked


def test_the_new_modules_import_under_isolated_mode_without_site() -> None:
    """The hooks import them with whatever `python` Claude Code finds (stdlib only)."""
    code = (
        "import sys; sys.path[:0] = [sys.argv[1], sys.argv[2]]; "
        "import guard_bridge; from core.verification import links, user_links"
    )
    hooks = str(REPO_ROOT / ".claude" / "hooks")
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-c", code, hooks, str(REPO_ROOT)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
