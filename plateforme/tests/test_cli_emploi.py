"""`cerveau emploi profil init|check|importer` and the cv.json importer (ADR-078): run by the user,
never an overwrite, and nothing printed quotes a value of the profile. `cerveau emploi effacer`
(ADR-081): nothing without --confirmer, never the profile, counts only in the journal."""

from __future__ import annotations

import json
import stat
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from core.audit.chain import AuditJournal
from core.emploi.importer import UNKNOWN, CvImportError, from_cv_json, to_yaml
from core.emploi.profile import OUTPUT_DIR, PROFILE_PATH, parse_profile
from interfaces.cli import emploi as cli_emploi
from interfaces.cli.main import app
from plugins.emploi import retention
from plugins.emploi.applications import APPLICATIONS_DIR, APPLICATIONS_FILE, ApplicationStore
from plugins.emploi.offers import OFFERS_FILE, OfferStore
from plugins.emploi.retention import Purged
from tests.emploi_offers import OFFER, PLAIN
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


# --- effacer (ADR-081) -------------------------------------------------------------------------


def _stored(home: Path) -> tuple[Path, Path]:
    """Two offers, one application with its e-mail, a profile and a PDF: what erase meets."""
    offers = OfferStore(home)
    applied = offers.add(OFFER, "coller", None, "2026-11-20")
    offers.add(PLAIN, "coller", None, "2026-11-21")
    found = ApplicationStore(home).create(applied.id, "2026-11-22")
    folder = home / APPLICATIONS_DIR / found.id
    folder.mkdir(parents=True)
    (folder / "candidature.eml").write_bytes(b"X-Unsent: 1\r\n\r\n")
    (home / PROFILE_PATH).write_text(EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
    pdf = home / OUTPUT_DIR / "cv.pdf"
    pdf.parent.mkdir(parents=True, exist_ok=True)
    pdf.write_bytes(b"%PDF-1.4 fictif")
    return folder, pdf


def _erasures(home: Path) -> list[dict[str, Any]]:
    journal = AuditJournal(home / "var" / "audit" / "journal.jsonl")
    return list(journal.payloads(actor="owner", event="DECISION", request_prefix="emploi-effacer-"))


def test_erase_without_the_flag_erases_nothing(home: Path) -> None:
    folder, _ = _stored(home)
    result = runner.invoke(app, ["emploi", "effacer"])
    assert result.exit_code == 1
    assert "Rien n'est effacé : relance avec --confirmer" in result.output
    assert (home / OFFERS_FILE).is_file() and (home / APPLICATIONS_FILE).is_file()
    assert (folder / "candidature.eml").is_file()
    assert _erasures(home) == []


def test_erase_counts_what_goes_and_keeps_the_profile_and_the_pdfs(home: Path) -> None:
    folder, pdf = _stored(home)
    (home / OFFERS_FILE).with_name("offres.db-journal").write_bytes(b"")
    profile = (home / PROFILE_PATH).read_text(encoding="utf-8")
    result = runner.invoke(app, ["emploi", "effacer", "--confirmer"])
    assert result.exit_code == 0, result.output
    assert "Effacé : 2 offre(s), 1 candidature(s), 1 courriel(s) .eml." in result.output
    assert "Le profil et les PDF de sorties/ restent." in result.output
    for gone in (OFFERS_FILE, APPLICATIONS_FILE, APPLICATIONS_DIR):
        assert not (home / gone).exists()
    assert not (home / OFFERS_FILE).with_name("offres.db-journal").exists()
    assert not folder.exists()
    assert (home / PROFILE_PATH).read_text(encoding="utf-8") == profile
    assert pdf.read_bytes() == b"%PDF-1.4 fictif"
    assert _erasures(home) == [
        {"effacement": "emploi", "offres": 2, "candidatures": 1, "courriels": 1}
    ]
    again = runner.invoke(app, ["emploi", "effacer", "--confirmer"])
    assert again.exit_code == 0, again.output
    assert "Effacé : 0 offre(s), 0 candidature(s), 0 courriel(s) .eml." in again.output


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links need a privilege on Windows")
def test_erase_never_follows_a_link_in_place_of_the_folder(home: Path, tmp_path: Path) -> None:
    elsewhere = tmp_path / "ailleurs"
    elsewhere.mkdir()
    (elsewhere / "offres.db").write_bytes(b"garde-moi")
    (home / "var").mkdir(exist_ok=True)
    (home / OFFERS_FILE).parent.symlink_to(elsewhere, target_is_directory=True)
    result = runner.invoke(app, ["emploi", "effacer", "--confirmer"])
    assert result.exit_code == 1
    assert "lien" in result.output and str(elsewhere) not in result.output
    assert (elsewhere / "offres.db").read_bytes() == b"garde-moi"
    assert _erasures(home) == []


@pytest.mark.parametrize("error", [PermissionError, IsADirectoryError])
def test_an_erase_stopped_by_the_system_says_so(
    home: Path, monkeypatch: pytest.MonkeyPatch, error: type[OSError]
) -> None:
    """A file held open on Windows (PermissionError) or a path turned into a folder: the user
    is told the erase is incomplete, with no path, and nothing is journaled."""

    def refuse(_home: Path) -> Purged:
        raise error("refus simulé", str(home))

    monkeypatch.setattr(cli_emploi, "erase", refuse)
    result = runner.invoke(app, ["emploi", "effacer", "--confirmer"])
    assert result.exit_code == 1
    assert f"Effacement incomplet ({error.__name__}) : relance la commande." in result.output
    assert str(home) not in result.output
    assert _erasures(home) == []


def test_an_erase_stopped_half_way_is_journaled(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Something already went when the system stopped the erase: the journal says the erase was
    incomplete, with what was to go and how many paths went, never a path (R11, review of PR3)."""
    folder, _ = _stored(home)

    def stuck(path: Any, *args: Any, **kwargs: Any) -> None:
        raise PermissionError("refus simulé", str(path))

    monkeypatch.setattr(retention.shutil, "rmtree", stuck)
    result = runner.invoke(app, ["emploi", "effacer", "--confirmer"])
    assert result.exit_code == 1
    assert "Effacement incomplet (PermissionError) : relance la commande." in result.output
    assert str(home) not in result.output
    assert not (home / OFFERS_FILE).exists() and (folder / "candidature.eml").is_file()
    assert _erasures(home) == [
        {
            "effacement": "emploi",
            "incomplet": True,
            "erreur": "PermissionError",
            "chemins_effaces": 2,
            "offres": 2,
            "candidatures": 1,
            "courriels": 1,
        }
    ]


def test_an_erase_refused_by_the_storage_says_why_and_journals_nothing(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A link in place of var/ or var/emploi/ (a junction on Windows): the refusal is shown as is,
    names no path, and nothing is journaled; runs on every system (the symlink test above is
    skipped on Windows)."""
    from plugins.emploi.storage import LINK_REFUSED, StorageError

    def refuse(_home: Path) -> Purged:
        raise StorageError(LINK_REFUSED)

    monkeypatch.setattr(cli_emploi, "erase", refuse)
    result = runner.invoke(app, ["emploi", "effacer", "--confirmer"])
    assert result.exit_code == 1
    assert LINK_REFUSED in result.output and str(home) not in result.output
    assert _erasures(home) == []
