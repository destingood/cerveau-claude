"""The truthfulness check (ADR-078) and its lexicon: the model orders and rewords, never adds."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from core.emploi.lexicon import (
    LEXICON_PATH,
    LexiconError,
    Term,
    default_lexicon,
    load_lexicon,
    normalise,
)
from core.emploi.profile import parse_profile
from core.emploi.truth import (
    LETTER_RULES,
    RULES,
    CvRequest,
    TruthError,
    check_cv,
    check_letter,
    formation_text,
    item_text,
    profile_texts,
)
from tests.emploi_support import example, example_data, lexicon

R1 = "exp-boutique-r1"  # « 112 % de l'objectif de ventes au premier trimestre 2026. »


def cv(**fields: Any) -> CvRequest:
    return CvRequest(document="cv_ats", **fields)


def refused(request: CvRequest) -> tuple[str, ...]:
    with pytest.raises(TruthError) as caught:
        if request.document == "lettre":
            check_letter(example(), request, lexicon())
        else:
            check_cv(example(), request, lexicon())
    return caught.value.problems


def letter(text: str) -> CvRequest:
    return CvRequest(document="lettre", lettre_texte=text)


# --- lexicon -----------------------------------------------------------------------------------


def test_the_lexicon_finds_terms_by_their_canonical_label() -> None:
    found = lexicon().terms("Titulaire d'un Master 2, anglophone ; Excel et négociations.")
    assert found == {
        Term("diplome", "Bac+5"),
        Term("langue", "Anglais"),
        Term("competence", "Excel"),
        Term("competence", "Négociation"),
    }
    assert lexicon().terms("le but est de vendre 120 m2") == {Term("competence", "Vente")}
    assert lexicon().terms("Je maîtrise le CRM.") == {Term("competence", "CRM")}  # not Bac+4
    assert normalise("  Bac+5 / MAÎTRISE ") == "bac 5 maitrise"
    assert default_lexicon() is default_lexicon()
    assert lexicon().terms_of(["Excel", "Word"]) == {
        Term("competence", "Excel"),
        Term("competence", "Word"),
    }


def test_the_lexicon_file_is_checked(tmp_path: Path) -> None:
    assert len(load_lexicon(LEXICON_PATH).forms) > 150
    with pytest.raises(LexiconError, match="lexique illisible"):
        load_lexicon(tmp_path / "absent.yaml")
    text = LEXICON_PATH.read_text(encoding="utf-8")
    double = tmp_path / "double.yaml"
    double.write_text(
        text.replace("  - libelle: SAP\n", "  - libelle: SAP\n    synonymes: [excel]\n"),
        encoding="utf-8",
    )
    with pytest.raises(LexiconError, match="forme en double"):
        load_lexicon(double)
    empty = tmp_path / "vide.yaml"
    empty.write_text(
        text.replace("  - libelle: SAP\n", "  - libelle: SAP\n    synonymes: ['+']\n"),
        encoding="utf-8",  # the lexicon holds accents: Windows' default encoding is not UTF-8
    )
    with pytest.raises(LexiconError, match="forme vide"):
        load_lexicon(empty)


# --- the request -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"document": "lettre"}, "lettre_texte est obligatoire"),
        ({"document": "lettre", "lettre_texte": "x", "selection": ["exp-maison"]}, "ni selection"),
        ({"document": "cv_ats", "lettre_texte": "x"}, "réservé à la lettre"),
        ({"document": "cv_ats", "selection": ["Exp 1"]}, "pattern"),
        ({"document": "cv_ats", "offre_id": "../x"}, "pattern"),
    ],
)
def test_a_malformed_request_is_refused(fields: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        CvRequest.model_validate(fields)


# --- the CV ------------------------------------------------------------------------------------


def test_an_empty_selection_takes_the_whole_profile_in_its_order() -> None:
    content, report = check_cv(example(), cv(), lexicon())
    assert [e.id for e, _ in content.experiences] == ["exp-boutique", "exp-maison"]
    assert len(content.experiences[0][1]) == 3
    assert [f.id for f in content.formations] == ["form-bts", "form-bac"]
    assert len(content.competences) == 5 and len(content.langues) == 2
    assert content.permis == ("B",) and content.accroche == example().accroche
    assert report.regles == RULES
    assert report.elements.display == "16\u00a0éléments"


def test_a_selection_orders_items_and_keeps_only_the_chosen_results() -> None:
    request = cv(
        selection=["comp-nego", "exp-maison", "exp-boutique", "exp-boutique-r3", R1, "lang-en"]
    )
    content, report = check_cv(example(), request, lexicon())
    assert [e.id for e, _ in content.experiences] == ["exp-maison", "exp-boutique"]
    assert content.experiences[1][1] == (
        "Formation de 3 nouveaux vendeurs aux techniques de vente et à l'encaissement.",
        "112 % de l'objectif de ventes au premier trimestre 2026.",
    )
    assert len(content.experiences[0][1]) == 2  # all its results by default
    assert [c.id for c in content.competences] == ["comp-nego"]
    assert content.formations == ()
    assert report.elements.value == 8


def test_a_rewording_keeps_its_numbers_and_dates() -> None:
    text = "Objectif de ventes dépassé : 112 % au premier trimestre 2026."
    content, report = check_cv(example(), cv(reformulations={R1: text}), lexicon())
    assert content.experiences[0][1][0] == text
    assert report.reformulations.value == 1
    assert report.nombres_et_dates.value == 2
    summary = "Conseillère de vente depuis six ans, je cherche un poste de commerciale en B2B."
    content, _ = check_cv(example(), cv(reformulations={"accroche": summary}), lexicon())
    assert content.accroche == summary


@pytest.mark.parametrize(
    ("rewording", "problem"),
    [
        ("130 % de l'objectif au premier trimestre 2026.", "(nombre)"),
        ("112 % de l'objectif en mars 2024.", "(nombre)"),
        ("112 % de l'objectif au premier trimestre 2026, en allemand.", "(langue)"),
        ("112 % de l'objectif, titulaire d'un master.", "(diplome)"),
        ("112 % de l'objectif grâce à Salesforce.", "(competence)"),
        ("112 % de l'objectif, {{identite.nom}}.", "variable interdite"),
        ("112 % de l'objectif, 12<b></b>500 clients.", "(nombre)"),
    ],
)
def test_a_rewording_that_adds_anything_is_refused(rewording: str, problem: str) -> None:
    problems = refused(cv(reformulations={R1: rewording}))
    assert any(problem in found and found.startswith(f"reformulations.{R1}") for found in problems)
    assert all("allemand" not in found and "130" not in found for found in problems)


def test_a_rewording_may_name_what_the_item_or_the_profile_holds() -> None:
    text = "112 % de l'objectif de ventes au premier trimestre 2026, en anglais, grâce au CRM."
    _content, report = check_cv(example(), cv(reformulations={R1: text}), lexicon())
    assert report.termes.value == 2


@pytest.mark.parametrize(
    ("request_", "problem"),
    [
        (cv(selection=["exp-inventee"]), "selection[0] : identifiant inconnu"),
        (cv(selection=["comp-nego", "comp-nego"]), "selection[1] : identifiant en double"),
        (cv(selection=["exp-boutique", R1, R1]), "selection[2] : identifiant en double"),
        (cv(selection=[R1]), f"{R1} : résultat choisi sans son expérience"),
        (cv(reformulations={"exp-boutique": "Directrice"}), "élément non modifiable"),
        (cv(reformulations={"form-bts": "Master"}), "élément non modifiable"),
        (cv(reformulations={"lang-en": "Anglais C2"}), "élément non modifiable"),
        (cv(reformulations={"zzz": "x"}), "reformulations.zzz : identifiant inconnu"),
        (cv(selection=["exp-maison"], reformulations={R1: "112 %"}), "résultat non choisi"),
        (
            cv(selection=["exp-boutique", "exp-boutique-r2"], reformulations={R1: "112 %"}),
            "résultat non choisi",
        ),
    ],
)
def test_identifiers_and_protected_fields(request_: CvRequest, problem: str) -> None:
    assert problem in " ; ".join(refused(request_))


def test_a_summary_the_profile_lacks_cannot_be_reworded() -> None:
    data = example_data()
    data.pop("accroche")
    with pytest.raises(TruthError, match="accroche : absente du profil"):
        check_cv(parse_profile(data), cv(reformulations={"accroche": "Vendeuse."}), lexicon())


@given(st.integers(min_value=0, max_value=10**6).filter(lambda n: n not in (112, 2026, 1)))
def test_no_number_foreign_to_the_item_ever_passes(number: int) -> None:
    text = f"112 % de l'objectif de ventes au premier trimestre 2026, puis {number} ventes."
    with pytest.raises(TruthError, match=r"\(nombre\)"):
        check_cv(example(), cv(reformulations={R1: text}), lexicon())


# --- the letter --------------------------------------------------------------------------------


def test_a_letter_draws_only_on_the_profile() -> None:
    text = (
        "Madame, Monsieur,\n\nTitulaire d'un BTS, je parle anglais et j'ai atteint 112 % de mon "
        "objectif.\n\n{{identite.prenom}} {{identite.nom}} — {{ identite.email }}"
    )
    _letter, report = check_letter(example(), letter(text), lexicon())
    assert report.regles == LETTER_RULES
    assert report.variables.value == 3
    assert report.termes.value == 2


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("Je parle allemand couramment.", "lettre : terme absent du profil (langue)"),
        ("Titulaire d'un master.", "lettre : terme absent du profil (diplome)"),
        ("J'ai atteint 150 % de mon objectif.", "lettre : chiffre ou date absent du profil"),
        ("Bonjour {{identite.salaire}}.", "lettre : variable inconnue"),
        ("Bonjour {{nom}}.", "lettre : variable inconnue"),
        ("Bonjour {{ x.", "lettre : accolades doubles hors d'une variable"),
        ("Bonjour x }}.", "lettre : accolades doubles hors d'une variable"),
    ],
)
def test_a_letter_that_adds_anything_is_refused(text: str, problem: str) -> None:
    assert problem in " ; ".join(refused(letter(text)))


def test_a_placeholder_the_profile_cannot_fill_is_refused() -> None:
    data = example_data()
    data["identite"].pop("telephone")
    with pytest.raises(TruthError, match=r"champ d'identité absent du profil \(telephone\)"):
        check_letter(parse_profile(data), letter("{{identite.telephone}}"), lexicon())


def test_the_texts_a_letter_may_draw_on_leave_the_identity_out() -> None:
    texts = " ".join(profile_texts(example()))
    assert "Boutique Exemple SARL" in texts and "2019" in texts
    assert "Exemple-Fictif" not in texts and "example.org" not in texts
    assert item_text(example().experiences[0]) == ""
    data = example_data()
    data["formations"][0].pop("annee")
    assert "2019" not in formation_text(parse_profile(data).formations[0])
    assert item_text(example().experiences[0].resultats[0]).startswith("112 %")
