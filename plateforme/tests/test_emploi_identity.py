"""The identity never leaves the plugin, not even through an error (review of PR1): a character the
font lacks is reported by field name, never by its code point, at load, at `profil check` and at
render; Hypothesis feeds names and addresses in any script."""

from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from mcp import Client
from typer.testing import CliRunner

from core.emploi.glyphs import UNPRINTABLE, identity_glyph_problems
from core.emploi.profile import PROFILE_PATH, ProfileError, load_profile, parse_profile
from core.emploi.render import RenderError, render_cv, render_letter
from core.emploi.truth import CvRequest, check_cv
from interfaces.cli.main import app
from plugins.emploi.server import build_server
from tests.conftest import REPO_ROOT
from tests.emploi_support import example_data, lexicon

TAG = "Zq"  # two letters no message of the plugin holds: a leaked value shows them
FIELDS = ("prenom", "nom", "adresse", "ville")
VALUES = st.text(
    alphabet=st.characters(blacklist_categories=("Cs", "Cc")), min_size=1, max_size=10
).filter(lambda text: text.strip() and "{" not in text and "}" not in text)


def _profile(field: str, value: str) -> dict[str, Any]:
    data = example_data()
    data["identite"][field] = f"{TAG}{value}"
    return data


def _leaks(text: str) -> bool:
    return TAG in text or "U+" in text


def _write(home: Path, data: dict[str, Any]) -> Path:
    path = home / PROFILE_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("identity", "fields"),
    [
        ({"prenom": "小明", "nom": "王"}, ["prenom", "nom"]),
        ({"prenom": "محمد", "nom": "علي"}, ["prenom", "nom"]),
        ({"prenom": "Ana", "nom": "Lopez", "adresse": "Villa \U0001f3e0 Soleil"}, ["adresse"]),
    ],
)
def test_an_unprintable_identity_names_its_fields_only(
    tmp_path: Path, identity: dict[str, str], fields: list[str]
) -> None:
    data = {**example_data(), "identite": identity}
    expected = tuple(f"identite.{field} : {UNPRINTABLE}" for field in fields)
    with pytest.raises(ProfileError) as at_load:
        load_profile(_write(tmp_path, data))
    assert at_load.value.problems == expected
    profil = parse_profile(data)  # past the load, the renderer refuses the same way
    content, _ = check_cv(profil, CvRequest(document="cv_ats"), lexicon())
    for render in (
        lambda: render_cv(content, profil.identite, "ats"),
        lambda: render_letter("Bonjour {{identite.prenom}}.", profil.identite, profil.titre),
    ):
        with pytest.raises(RenderError) as caught:
            render()
        assert str(caught.value) == " ; ".join(expected)
    for value in identity.values():
        assert value not in str(at_load.value)
        assert all(f"U+{ord(ch):04X}" not in str(at_load.value) for ch in value)


def test_profil_check_says_it_early(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CERVEAU_HOME", str(tmp_path))
    _write(tmp_path, {**example_data(), "identite": {"prenom": "小明", "nom": "王"}})
    result = CliRunner().invoke(app, ["emploi", "profil", "check"])
    assert result.exit_code == 1
    assert f"- identite.nom : {UNPRINTABLE}" in result.output
    assert "王" not in result.output and "U+" not in result.output


def test_identity_glyph_problems_skip_empty_fields() -> None:
    assert identity_glyph_problems({"prenom": "Ana", "adresse": None, "ville": ""}) == []


@settings(max_examples=60, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(field=st.sampled_from(FIELDS), value=VALUES)
def test_no_identity_value_nor_code_point_reaches_a_load_error(
    tmp_path: Path, field: str, value: str
) -> None:
    try:
        load_profile(_write(tmp_path, _profile(field, value)))
    except ProfileError as exc:
        assert not _leaks(str(exc)), str(exc)


@settings(
    max_examples=25,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(field=st.sampled_from(FIELDS), value=VALUES)
def test_no_identity_value_nor_code_point_reaches_the_model(
    tmp_path: Path, field: str, value: str
) -> None:
    home = tmp_path / "projet"
    if not (home / "config").exists():
        shutil.copytree(REPO_ROOT / "config", home / "config")
    _write(home, _profile(field, value))

    async def go() -> list[Any]:
        async with Client(build_server(home, home / "config")) as client:
            return [
                await client.call_tool("profil", {}),
                await client.call_tool("cv", {"document": "cv_ats"}),
                await client.call_tool(
                    "cv", {"document": "lettre", "lettre_texte": "Bonjour, {{identite.prenom}}."}
                ),
            ]

    for result in asyncio.run(go()):
        shown = " ".join(getattr(block, "text", "") for block in result.content)
        shown += json.dumps(result.structured_content or {}, ensure_ascii=False)
        assert not _leaks(shown), shown
