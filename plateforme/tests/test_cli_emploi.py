"""`cerveau emploi profil init|check|importer` and the cv.json importer (ADR-078): run by the user,
never an overwrite, and nothing printed quotes a value of the profile."""

from __future__ import annotations

import json
import stat
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from core.emploi.importer import UNKNOWN, CvImportError, from_cv_json, to_yaml
from core.emploi.profile import PROFILE_PATH, parse_profile
from interfaces.cli.main import app
from tests.emploi_support import EXAMPLE, TEMPLATE

runner = CliRunner()
# The skill's MODELE (skills/carriere-commerciale/scripts/cv.py), filled with fictional values.
CV_JSON: dict[str, Any] = {
    "nom": "Dominique Exemple-Démo",
    "titre": "Vendeur conseil — informatique, téléphonie, multimédia",
    "contact": {
        "telephone": "06 39 98 00 45",
        "email": "dominique@example.org",
        "ville": "Villefictive",
        "linkedin": "linkedin.example.org/in/dominique",
    },
    "accroche": "Vendeur depuis trois ans, je cherche un poste en B2B.",
    "experiences": [
        {
            "poste": "Vendeur",
            "entreprise": "Magasin Démo",
            "lieu": "Villefictive",
            "debut": "2023-09",
            "fin": "",
            "resultats": ["112 % de l'objectif de ventes au T1 2026.", ""],
        }
    ],
    "formations": [{"diplome": "BTS NDRC", "ecole": "Lycée Fictif", "annee": "2023", "detail": ""}],
    "competences": ["Prospection téléphonique", "Négociation", ""],
    "langues": ["Français (langue maternelle)", "Anglais (B2)", "Espagnol"],
    "centres_interet": ["Football en club"],
}
SECRETS = ("Dominique", "06 39 98 00 45", "dominique@example.org")


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("CERVEAU_HOME", str(tmp_path))
    return tmp_path


def invoke(*args: str) -> Any:
    return runner.invoke(app, ["emploi", "profil", *args])


# --- importer ----------------------------------------------------------------------------------


def test_a_cv_json_becomes_a_valid_profile_with_identifiers() -> None:
    profil = parse_profile(from_cv_json(CV_JSON))
    assert (profil.identite.prenom, profil.identite.nom) == ("Dominique", "Exemple-Démo")
    assert profil.identite.lien == "https://linkedin.example.org/in/dominique"
    assert [r.id for r in profil.experiences[0].resultats] == ["exp-1-r1"]
    assert profil.experiences[0].fin is None
    assert profil.formations[0].annee == 2023 and profil.formations[0].detail is None
    assert [c.id for c in profil.competences] == ["comp-1", "comp-2"]
    assert [(lang.langue, lang.cecrl) for lang in profil.langues] == [
        ("Français", "maternelle"),
        ("Anglais", "B2"),
        ("Espagnol", None),
    ]
    assert profil.centres_interet == ("Football en club",)
    assert parse_profile(yaml.safe_load(to_yaml(from_cv_json(CV_JSON)))) == profil


def test_what_the_format_cannot_say_is_a_marker() -> None:
    data = from_cv_json(
        {"nom": "Seul", "experiences": [{}], "formations": [{"annee": "vers 2020"}]}
    )
    assert data["identite"] == {"prenom": "Seul", "nom": UNKNOWN}
    assert data["titre"] == UNKNOWN
    assert data["experiences"][0]["poste"] == UNKNOWN
    assert data["formations"][0]["annee"] is None
    assert from_cv_json({})["identite"] == {"prenom": UNKNOWN, "nom": UNKNOWN}
    assert from_cv_json({"contact": "x"})["identite"]["prenom"] == UNKNOWN
    assert from_cv_json({"contact": {"linkedin": "https://a.example"}})["identite"]["lien"] == (
        "https://a.example"
    )


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ([], "un objet JSON est attendu"),
        ({"experiences": "x"}, "« experiences » doit être une liste d'objets"),
        ({"formations": [3]}, "« formations » doit être une liste d'objets"),
        ({"competences": "Vente"}, "« competences » doit être une liste de textes"),
        ({"langues": [{"a": 1}]}, "« langues » doit être une liste de textes"),
    ],
)
def test_a_malformed_cv_json_is_refused(data: Any, message: str) -> None:
    with pytest.raises(CvImportError, match=message):
        from_cv_json(data)


# --- the commands ------------------------------------------------------------------------------


def test_init_copies_the_template_privately_and_never_overwrites(home: Path) -> None:
    result = invoke("init")
    assert result.exit_code == 0, result.output
    path = home / PROFILE_PATH
    assert path.read_text(encoding="utf-8") == TEMPLATE.read_text(encoding="utf-8")
    if sys.platform != "win32":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    path.write_text("mon profil", encoding="utf-8")
    again = invoke("init")
    assert again.exit_code == 1
    assert "rien n'est écrasé" in again.output
    assert path.read_text(encoding="utf-8") == "mon profil"


def test_check_lists_problems_by_path_then_counts(home: Path) -> None:
    assert invoke("init").exit_code == 0
    result = invoke("check")
    assert result.exit_code == 1
    assert "- identite.prenom : à remplir (A_DEFINIR)" in result.output
    (home / PROFILE_PATH).write_text(EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
    result = invoke("check")
    assert result.exit_code == 0, result.output
    assert "2 expérience(s), 5 résultat(s), 2 formation(s), 5 compétence(s), 2 langue(s)" in (
        result.output
    )
    for value in ("Camille", "example.org", "06 39 98"):
        assert value not in result.output


def test_check_without_a_profile(home: Path) -> None:
    result = invoke("check")
    assert result.exit_code == 1
    assert "profil absent" in result.output


def test_importer_writes_then_checks_without_quoting_a_value(home: Path, tmp_path: Path) -> None:
    source = tmp_path / "cv.json"
    source.write_text(json.dumps(CV_JSON, ensure_ascii=False), encoding="utf-8")
    result = invoke("importer", str(source))
    assert result.exit_code == 0, result.output
    assert "Profil valide" in result.output
    assert parse_profile(yaml.safe_load((home / PROFILE_PATH).read_text(encoding="utf-8")))
    for value in SECRETS:
        assert value not in result.output
    assert invoke("importer", str(source)).exit_code == 1  # never an overwrite


def test_importer_says_what_is_wrong_with_the_file(home: Path, tmp_path: Path) -> None:
    source = tmp_path / "cv.json"
    assert "cv.json illisible (FileNotFoundError)" in invoke("importer", str(source)).output
    source.write_text('{"nom": "Dominique",\n"titre": }', encoding="utf-8")
    result = invoke("importer", str(source))
    assert result.exit_code == 1 and "JSON invalide (ligne 2)" in result.output
    assert "Dominique" not in result.output
    source.write_text("[]", encoding="utf-8")
    assert "un objet JSON est attendu" in invoke("importer", str(source)).output
    source.write_text(json.dumps({"nom": "Seul"}), encoding="utf-8")
    result = invoke("importer", str(source))
    assert result.exit_code == 1  # written, then checked: the markers are to fill
    assert "- identite.nom : à remplir (A_DEFINIR)" in result.output
    assert not (home / PROFILE_PATH).is_symlink()
