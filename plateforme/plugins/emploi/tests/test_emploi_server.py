"""The emploi MCP server, called in process through the SDK client, on the fictional profile."""

from __future__ import annotations

import asyncio
import json
import runpy
import shutil
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from mcp import Client
from mcp.types import CallToolResult

from core.audit.chain import AuditJournal
from core.emploi.lexicon import LexiconError
from core.emploi.profile import PROFILE_PATH
from core.governance.demotion import demote
from core.policy.engine import KILL_SWITCH_FILE
from core.registry.manifest import validate_plugin
from core.verification.figures import figures_in
from plugins.emploi import server as server_module
from plugins.emploi.server import INVALID_CONFIG, NOTHING_SENT, build_server

PLUGIN = Path(__file__).resolve().parents[1]
ROOT = PLUGIN.parents[1]
EXAMPLE = ROOT / "domain_packs" / "emploi" / "exemples" / "profil.exemple.yaml"
MANIFEST = yaml.safe_load((PLUGIN / "plugin.yaml").read_text(encoding="utf-8"))
SPECS = {tool["name"]: tool for tool in MANIFEST["tools"]}
GOLDEN = [
    json.loads(line)
    for line in (PLUGIN / MANIFEST["evals"]["golden"]).read_text(encoding="utf-8").splitlines()
    if line.strip()
]
IDENTITY = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))["identite"]
IDENTITY_VALUES = [str(value) for value in IDENTITY.values()] + ["17/05/1994"]


@pytest.fixture
def home(tmp_path: Path) -> Path:
    """A project with the fictional profile and a copy of config/."""
    shutil.copytree(ROOT / "config", tmp_path / "config")
    (tmp_path / PROFILE_PATH).parent.mkdir(parents=True)
    shutil.copy(EXAMPLE, tmp_path / PROFILE_PATH)
    return tmp_path


def run(server: Any, action: Callable[[Client], Awaitable[Any]]) -> Any:
    async def go() -> Any:
        async with Client(server) as client:
            return await action(client)

    return asyncio.run(go())


def call(home: Path, tool: str, arguments: dict[str, Any], **kw: Any) -> CallToolResult:
    server = build_server(home, home / "config", **kw)
    return run(server, lambda c: c.call_tool(tool, arguments))


def error_text(result: CallToolResult) -> str:
    assert result.is_error
    return " ".join(getattr(block, "text", "") for block in result.content)


def compact(result: CallToolResult) -> str:
    assert not result.is_error, error_text(result)
    return json.dumps(result.structured_content, ensure_ascii=False, separators=(",", ":"))


def test_the_plugin_passes_the_registry() -> None:
    result = validate_plugin(PLUGIN)
    assert result.ok, result.errors


def test_published_tools_match_the_manifest_and_schemas(home: Path) -> None:
    tools = run(build_server(home, home / "config"), lambda c: c.list_tools()).tools
    assert sorted(t.name for t in tools) == sorted(SPECS)
    for tool in tools:
        spec = SPECS[tool.name]
        assert tool.description == spec["description"]
        assert server_module.DESCRIPTIONS[tool.name] == spec["description"]
        assert tool.annotations is not None  # the hints a client sees are the manifest's
        assert tool.annotations.model_dump(by_alias=True, exclude_none=True) == spec["annotations"]
        for kind, schema in (
            ("input_schema", tool.input_schema),
            ("output_schema", tool.output_schema),
        ):
            on_disk = json.loads((PLUGIN / spec[kind]).read_text(encoding="utf-8"))
            on_disk.pop("$schema")
            assert schema == on_disk, f"{spec[kind]} is stale: regenerate it from the server"


def test_no_tool_sends_anything() -> None:
    """ADR-078: nothing in this plugin is of class COMMUNICATION_EXTERNE. ADR-080 changes one
    premise: offres reads a link the user gives, so it alone opens the world. The review of PR2
    changes another, as the user decided on 02/12/2026: offres keeps what it is given under
    var/emploi/ (ECRITURE_INTERNE, so not read-only); it still sends and destroys nothing."""
    assert {spec["action_class"] for spec in SPECS.values()} == {
        "LECTURE",
        "CALCUL",
        "ECRITURE_INTERNE",
    }
    opened = [name for name, spec in SPECS.items() if spec["annotations"]["openWorldHint"]]
    assert opened == ["offres"]
    assert SPECS["offres"]["action_class"] == "ECRITURE_INTERNE"
    assert SPECS["offres"]["annotations"]["readOnlyHint"] is False
    assert not any(spec["annotations"]["destructiveHint"] for spec in SPECS.values())


@pytest.mark.parametrize("case", GOLDEN, ids=[case["id"] for case in GOLDEN])
def test_golden_cases(home: Path, case: dict[str, Any]) -> None:
    result = call(home, case["tool"], case["arguments"])
    assert result.is_error is case["expected"]["is_error"]
    text = error_text(result) if result.is_error else compact(result)
    assert case["expected"]["contains"] in text
    for value in IDENTITY_VALUES:  # the identity never reaches a model (ADR-078)
        assert value not in text


def test_the_profile_shows_placeholders_and_items(home: Path) -> None:
    data = call(home, "profil", {}).structured_content
    assert data is not None
    identity = data["profil"]["identite"]
    assert identity["email"] == "{{identite.email}}"
    assert set(identity) == set(IDENTITY)
    assert data["elements"]["display"] == "16\u00a0éléments"
    assert figures_in(data)[1] == []  # every number is a figure (R1)


def test_the_cv_is_written_under_var_and_deterministic(home: Path) -> None:
    first = call(home, "cv", {"document": "cv_ats"}).structured_content
    again = call(home, "cv", {"document": "cv_ats"}).structured_content
    assert first == again
    assert first is not None
    (written,) = first["fichiers"]
    assert written["chemin"].startswith("var/emploi/sorties/")
    assert written["chemin"].endswith("/cv_ats.pdf")
    path = home / written["chemin"]
    assert path.read_bytes().startswith(b"%PDF")
    assert first["dossier"] == Path(written["chemin"]).parent.as_posix()
    assert first["rappel"] == NOTHING_SENT
    assert not list(path.parent.glob(".*"))  # no partial file left behind
    assert figures_in(first)[1] == []
    other = call(home, "cv", {"document": "cv_ats", "selection": ["exp-maison"]})
    assert other.structured_content["dossier"] != first["dossier"]  # type: ignore[index]


def test_the_kill_switch_refuses_the_write(home: Path) -> None:
    (home / KILL_SWITCH_FILE).parent.mkdir(parents=True)
    (home / KILL_SWITCH_FILE).write_text("", encoding="utf-8")
    assert "kill switch" in error_text(call(home, "cv", {"document": "cv_ats"}))
    assert not (home / "var" / "emploi" / "sorties").exists()


def test_a_domain_back_at_n0_refuses_the_write(home: Path) -> None:
    path = home / "config" / "autonomy.yaml"
    text = path.read_text(encoding="utf-8")
    path.write_text(
        text.replace(
            "emploi:      { level: N1, max_level: N1 }", "emploi: { level: N0, max_level: N1 }"
        ),
        encoding="utf-8",
    )
    assert "ECRITURE_INTERNE × N0 : refus" in error_text(call(home, "cv", {"document": "cv_ats"}))


def test_an_invalid_configuration_refuses(home: Path) -> None:
    (home / "config" / "autonomy.yaml").write_text("domains: 3\n", encoding="utf-8")
    assert error_text(call(home, "cv", {"document": "cv_ats"})).endswith(INVALID_CONFIG)


def test_a_missing_profile_is_said_without_a_value(home: Path) -> None:
    (home / PROFILE_PATH).unlink()
    assert "cerveau emploi profil init" in error_text(call(home, "profil", {}))
    assert "profil absent" in error_text(call(home, "cv", {"document": "cv_ats"}))


def test_an_invalid_request_names_its_fields(home: Path) -> None:
    text = error_text(call(home, "cv", {"document": "lettre"}))
    assert "lettre_texte est obligatoire" in text


def test_a_broken_lexicon_refuses(home: Path) -> None:
    def broken() -> Any:
        raise LexiconError("lexique illisible (OSError)")

    result = call(home, "cv", {"document": "cv_ats"}, lexicon=broken)
    assert "lexique illisible" in error_text(result)


def test_a_character_the_font_lacks_refuses_without_writing(home: Path) -> None:
    profile = yaml.safe_load((home / PROFILE_PATH).read_text(encoding="utf-8"))
    profile["titre"] = "Vendeuse 🙂"
    (home / PROFILE_PATH).write_text(yaml.safe_dump(profile, allow_unicode=True), "utf-8")
    text = error_text(call(home, "cv", {"document": "cv_design"}))
    assert "caractère absent de la police : U+1F642" in text
    assert not list((home / "var" / "emploi" / "sorties").rglob("*.pdf"))


def test_a_link_on_the_output_path_is_refused(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A link under var/emploi/ could send the PDF elsewhere: refused before any write. The link
    is simulated, so that the test runs where links need a privilege (Windows)."""
    outputs = home / "var" / "emploi" / "sorties"
    real = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda path: path == outputs or real(path))
    assert "lien symbolique" in error_text(call(home, "cv", {"document": "cv_ats"}))
    assert not outputs.exists()


def test_a_demoted_domain_refuses_the_write(home: Path) -> None:
    """ADR-067: a demotion recorded under var/governance/ brings emploi to N0, where the plugin's
    own policy check refuses the write, whatever autonomy.yaml says."""
    journal = AuditJournal(home / "var" / "audit" / "journal.jsonl")
    done = demote(
        home,
        journal,
        levels={"emploi": "N1"},
        trigger="nightly_eval_failure",
        triggers=("nightly_eval_failure",),
        reason="hebdo-test",
        now=datetime(2026, 12, 2, 9, 0).astimezone(),
    )
    assert [(d.domain, d.to_level) for d in done] == [("emploi", "N0")]
    assert "ECRITURE_INTERNE × N0 : refus" in error_text(call(home, "cv", {"document": "cv_ats"}))
    assert not call(home, "profil", {}).is_error  # reading stays allowed at N0


def test_the_server_serves_cerveau_home(monkeypatch: pytest.MonkeyPatch, home: Path) -> None:
    seen: list[tuple[Path, Path]] = []

    class Fake:
        def run(self) -> None:
            pass

    def fake_build(project: Path, config_dir: Path) -> Fake:
        seen.append((project, config_dir))
        return Fake()

    monkeypatch.setattr(server_module, "build_server", fake_build)
    monkeypatch.setenv("CERVEAU_HOME", str(home))
    server_module.main()
    assert seen == [(home, home / "config")]


def test_python_dash_m_starts_the_server(monkeypatch: pytest.MonkeyPatch) -> None:
    ran: list[str] = []
    monkeypatch.setattr(server_module, "main", lambda: ran.append("main"))
    runpy.run_module("plugins.emploi", run_name="__main__")
    assert ran == ["main"]
