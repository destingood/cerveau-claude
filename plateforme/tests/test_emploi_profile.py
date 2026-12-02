"""The job profile (ADR-078): schema, errors that never quote a value, the public view, and the
fictional example of the repository."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from core.emploi.profile import (
    IDENTITY_FIELDS,
    MAX_PROFILE_BYTES,
    PROFILE_PATH,
    ProfileError,
    load_profile,
    month_words,
    outputs_location,
    parse_profile,
    profile_location,
    read_yaml,
)
from tests.conftest import REPO_ROOT
from tests.emploi_support import EXAMPLE, TEMPLATE, example, example_data, identity_values

SECRET = "Valeur-Secrète-Témoin"  # noqa: S105 (a canary)


def _problems(data: Any) -> tuple[str, ...]:
    with pytest.raises(ProfileError) as caught:
        parse_profile(data)
    assert SECRET not in str(caught.value)
    return caught.value.problems


def test_the_example_loads_with_stable_identifiers() -> None:
    profil = load_profile(EXAMPLE)
    assert [e.id for e in profil.experiences] == ["exp-boutique", "exp-maison"]
    assert len(profil.items()) == 16
    assert profil.experiences[0].period() == "septembre 2021 – aujourd'hui"
    assert profil.experiences[1].period() == "juin 2019 – août 2021"
    assert profil.identite.value("date_naissance") == "17/05/1994"
    assert profil.identite.value("adresse") is not None


def test_the_example_is_fictional() -> None:
    """The repository is public: no real person, no real way to reach one (ADR-078)."""
    identity = example().identite
    assert identity.email is not None and identity.email.endswith("@example.org")  # RFC 2606
    assert identity.lien is not None and ".example.org/" in identity.lien
    assert identity.telephone is not None
    assert re.sub(r"\D", "", identity.telephone).startswith("063998")  # ARCEP fiction range
    assert identity.code_postal == "99999"  # no such postal code
    text = EXAMPLE.read_text(encoding="utf-8")
    assert "Exemple" in identity.nom and "Fictif" in identity.nom
    for experience in example().experiences:
        assert re.search(r"Exemple|Démo|Fictif", experience.entreprise)
    for formation in example().formations:
        assert re.search(r"Exemple|Démo|Fictif", formation.ecole)
    assert "fictif" in text.casefold()


def test_the_real_profile_is_ignored_by_git() -> None:
    for path in (PROFILE_PATH, PROFILE_PATH.parent / "sorties" / "x" / "cv_ats.pdf"):
        checked = subprocess.run(
            ["git", "check-ignore", "-q", str(path)], cwd=REPO_ROOT, check=False
        )
        assert checked.returncode == 0, path


def test_the_template_parses_but_asks_for_every_marker() -> None:
    problems = _problems(read_yaml(TEMPLATE.read_text(encoding="utf-8")))
    assert "identite.prenom : à remplir (A_DEFINIR)" in problems
    assert "titre : à remplir (A_DEFINIR)" in problems
    assert "experiences[0].resultats[0].texte : à remplir (A_DEFINIR)" in problems


def test_the_public_view_hides_the_identity() -> None:
    public = example().public()
    assert public["identite"] == {name: f"{{{{identite.{name}}}}}" for name in IDENTITY_FIELDS}
    assert "version" not in public
    assert public["formations"][0]["annee"] == "2019"
    shown = str(public)
    for value in identity_values():
        assert value not in shown


def test_the_public_view_lists_only_the_identity_the_profile_has() -> None:
    data = example_data()
    data["identite"] = {"prenom": "A", "nom": "B"}
    data["formations"][0].pop("annee")
    public = parse_profile(data).public()
    assert set(public["identite"]) == {"prenom", "nom"}
    assert public["formations"][0]["annee"] is None


def test_the_digest_follows_the_content() -> None:
    data = example_data()
    first = parse_profile(data).digest()
    data["titre"] = "Autre titre"
    assert parse_profile(data).digest() != first
    assert example().digest() == first


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (lambda d: d["identite"].update(email=SECRET), "identite.email : format invalide"),
        (lambda d: d["identite"].update(telephone=SECRET), "identite.telephone : format invalide"),
        (lambda d: d["identite"].update(lien="{{x}}"), "identite.lien : format invalide"),
        (lambda d: d["identite"].pop("nom"), "identite.nom : champ obligatoire absent"),
        (lambda d: d.update(inconnu=SECRET), "<champ> : champ inconnu"),
        # a key may be a value written in the wrong place: never echoed (review of PR1)
        (lambda d: d["identite"].update(dupont="x"), "identite.<champ> : champ inconnu"),
        (lambda d: d.update({SECRET: 1}), "<champ> : champ inconnu"),
        (lambda d: d.update(titre="x" * 161), "titre : texte trop long"),
        (lambda d: d.update(titre=""), "titre : texte vide"),
        (lambda d: d.update(titre=f"{SECRET} {{{{x}}}}"), "titre : accolades doubles interdites"),
        (lambda d: d.update(titre=f"{SECRET}\x07"), "titre : caractère de contrôle interdit"),
        (lambda d: d.update(titre=3), "titre : texte attendu"),
        (lambda d: d.update(experiences=SECRET), "experiences : liste attendue"),
        (lambda d: d.update(identite=SECRET), "identite : bloc attendu"),
        (lambda d: d["experiences"][0].update(debut="2021-13"), "experiences[0].debut : format"),
        (
            lambda d: d["experiences"][1].update(fin="2018-01"),
            "experiences[1] : fin antérieure au début",
        ),
        (lambda d: d["langues"][1].update(cecrl="B3"), "langues[1].cecrl : valeur hors de la"),
        (lambda d: d["formations"][0].update(annee="deux"), "formations[0].annee : nombre entier"),
        (
            lambda d: d["formations"][0].update(annee=1900),
            "formations[0].annee : nombre trop petit",
        ),
        (
            lambda d: d["formations"][0].update(annee=2200),
            "formations[0].annee : nombre trop grand",
        ),
        (lambda d: d["identite"].update(date_naissance=SECRET), "identite.date_naissance : date"),
        (lambda d: d.update(permis=["B", "B"]), "permis : catégorie de permis en double"),
        (lambda d: d.update(centres_interet=["x"] * 11), "centres_interet : trop d'éléments"),
        (lambda d: d["competences"][0].update(id="comp-nego"), "identifiant d'élément en double"),
        (lambda d: d["competences"][0].update(id="accroche"), "réservé au résumé"),
        (lambda d: d.update(version=2), "version : valeur hors de la liste permise"),
        (lambda d: d["identite"].update(code_postal=SECRET), "identite.code_postal : format"),
        (lambda d: d["experiences"][0].update(resultats=[{"id": "r", "texte": 5}]), "texte"),
        (lambda d: d["competences"][0].update(id=None), "competences[0].id : texte attendu"),
        (lambda d: d["competences"].append(SECRET), "competences[5] : bloc attendu"),
        (lambda d: d["experiences"][0].update(resultats=[[]]), "resultats[0] : bloc attendu"),
    ],
)
def test_a_problem_names_its_path_never_its_value(change: Any, problem: str) -> None:
    data = example_data()
    change(data)
    assert any(problem in found for found in _problems(data)), _problems(data)


@given(st.text(min_size=1, max_size=40).filter(lambda t: t.strip() and "\x00" not in t))
def test_no_invalid_value_is_ever_quoted(value: str) -> None:
    data = example_data()
    tagged = f"Zq9{value}"
    data["identite"]["email"] = f"{tagged} @@"
    data["experiences"][0]["debut"] = tagged
    data["titre"] = f"{tagged}{{{{"
    with pytest.raises(ProfileError) as caught:
        parse_profile(data)
    assert "Zq9" not in str(caught.value)


def test_a_missing_unreadable_or_huge_profile(tmp_path: Path) -> None:
    path = tmp_path / "profil.yaml"
    with pytest.raises(ProfileError, match="profil absent : lancer `cerveau emploi profil init`"):
        load_profile(path)
    path.write_bytes(b"titre: \xff\xfe")
    with pytest.raises(ProfileError, match="UTF-8 attendu"):
        load_profile(path)
    path.write_text("x" * (MAX_PROFILE_BYTES + 1), encoding="utf-8")
    with pytest.raises(ProfileError, match="profil trop gros"):
        load_profile(path)
    path.unlink()
    path.mkdir()
    with pytest.raises(ProfileError, match="profil illisible"):
        load_profile(path)


def test_a_yaml_error_names_its_line_only(tmp_path: Path) -> None:
    path = tmp_path / "profil.yaml"
    path.write_text(f"titre: ok\nnom: [{SECRET}\n", encoding="utf-8")
    with pytest.raises(ProfileError) as caught:
        load_profile(path)
    assert caught.value.problems == ("YAML invalide (ligne 3)",)
    with pytest.raises(ProfileError, match="YAML invalide"):
        read_yaml("\x00")


def test_a_yaml_error_without_a_mark(monkeypatch: pytest.MonkeyPatch) -> None:
    import yaml

    def broken(_raw: str) -> None:
        raise yaml.YAMLError("sans repère")

    monkeypatch.setattr(yaml, "safe_load", broken)
    with pytest.raises(ProfileError) as caught:
        read_yaml("x")
    assert caught.value.problems == ("YAML invalide",)


def test_months_and_locations() -> None:
    assert month_words("2021-03") == "mars 2021"
    assert month_words("2019") == "2019"
    home = Path("/projet")
    assert profile_location(home) == home / "var" / "emploi" / "profil.yaml"
    assert outputs_location(home) == home / "var" / "emploi" / "sorties"
