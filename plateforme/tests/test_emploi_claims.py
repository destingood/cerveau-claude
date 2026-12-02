"""What a rewording or a letter may claim (core/emploi/claims.py, review of PR1): script, numbers
in words, proper names, job titles, levels and driving licences, unit by unit and through the
truthfulness check, whose refusal names a category and never the words."""

from __future__ import annotations

from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from core.emploi.claims import (
    job_title_problem,
    language_level_problem,
    licence_problem,
    mastery_problem,
    normalised,
    number_words_problem,
    proper_name_problem,
    script_problem,
    without_phrases,
)
from core.emploi.profile import parse_profile
from core.emploi.truth import CvRequest, TruthError, check_cv, check_letter, profile_texts
from tests.emploi_support import example, example_data, lexicon
from tests.emploi_words import in_words

R1 = "exp-boutique-r1"
BASE = "112 % de l'objectif de ventes au premier trimestre 2026"
SOURCE = [f"{BASE}.", "Conseillère de vente\nBoutique Exemple SARL\nseptembre 2021"]


def known() -> set[Any]:
    return lexicon().terms_of(profile_texts(example()))


def rewording(text: str) -> tuple[str, ...]:
    request = CvRequest(
        document="cv_ats", selection=("exp-boutique", R1), reformulations={R1: text}
    )
    with pytest.raises(TruthError) as caught:
        check_cv(example(), request, lexicon())
    return caught.value.problems


def letter(text: str) -> tuple[str, ...]:
    with pytest.raises(TruthError) as caught:
        check_letter(example(), CvRequest(document="lettre", lettre_texte=text), lexicon())
    return caught.value.problems


# --- script ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "Pythоn",  # Cyrillic о
        "Py​thon",  # zero-width space
        "Pyt­hon",  # soft hyphen
        "Pуthon",  # Cyrillic у
        "١٣٠ clients",  # Arabic-Indic digits
        "é́",  # combining marks left after NFKC
        "a‮b",  # bidi override
        "a\x07b",  # control character
        "Αθήνα",  # Greek
    ],
)
def test_a_character_that_hides_a_word_or_a_number_is_refused(text: str) -> None:
    assert script_problem(normalised(text))


def test_latin_french_and_its_punctuation_pass() -> None:
    text = "Élève, œuvre, ça ; « oui » — l’été, aujourdʼhui : 12 % !\nÀ bientôt."
    assert not script_problem(normalised(text))
    assert normalised("Ｐｙｔｈｏｎ ¹³⁰") == "Python 130"


# --- numbers in words, multipliers, Roman numerals ------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "fort de dix ans d'expérience",
        "trente clients par jour",
        "quatre cents clients",
        "depuis deux mille dix-huit",
        "chiffre d'affaires x3",
        "×3 sur les ventes",
        "3x plus de ventes",
        "ventes doublées",
        "chiffre d'affaires multiplié par deux",
        "avec CXII clients",
    ],
)
def test_a_number_the_source_lacks_is_refused(text: str) -> None:
    assert number_words_problem(text, SOURCE)


@pytest.mark.parametrize(
    "text",
    [
        "un objectif dépassé, une équipe formée",  # articles
        "trois nouveaux vendeurs",  # the source writes 3
        "deux mille vingt-six",  # the source's year
        "un CV et un CDI",  # acronyms, not Roman numerals
    ],
)
def test_a_number_the_source_holds_passes(text: str) -> None:
    sources = [*SOURCE, "Formation de 3 nouveaux vendeurs"]
    assert not number_words_problem(text, sources)


def test_a_multiplier_the_source_holds_passes() -> None:
    assert not number_words_problem("ventes x3", ["ventes x3 en un an"])
    assert not number_words_problem("ventes doublées", ["ventes doublées en 2024"])


@settings(max_examples=60)
@given(st.integers(min_value=2, max_value=999_999).filter(lambda n: n not in (112, 2026, 2021)))
def test_no_number_in_words_foreign_to_the_source_passes(number: int) -> None:
    assert number_words_problem(f"{BASE}, puis {in_words(number)} ventes.", SOURCE)


# --- proper names and job titles -------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "après trois ans chez Google",
        "diplômée de Sciences Po",
        "Expérience chez L'Oréal",
        "en Python",
        "SQL et Kubernetes",
        "premier vendeur de France",
    ],
)
def test_a_proper_name_the_profile_lacks_is_refused(text: str) -> None:
    assert proper_name_problem(text, [*SOURCE, *profile_texts(example())], lexicon(), known())


@pytest.mark.parametrize(
    "text",
    [
        "Objectif dépassé chez Boutique Exemple SARL",  # sentence start, then the employer
        "Madame, Monsieur, je maîtrise le CRM et Excel en B2B",  # common words, profile skills
        "Anglais B2, permis B",  # a level and a licence: checked apart
        "je parle English",  # a lexicon form of a language the profile holds
        "Conseillère de vente. Négociation avancée.",  # each sentence opens with a capital
    ],
)
def test_a_proper_name_the_profile_holds_passes(text: str) -> None:
    assert not proper_name_problem(text, [*SOURCE, *profile_texts(example())], lexicon(), known())


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("Je rejoins Société Fictive SA.", "Je rejoins entreprise."),
        ("chez SOCIETE  fictive sa, puis", "chez entreprise, puis"),  # normalised words
        ("Fictive SA et Société Fictive SA", "Fictive SA et entreprise"),  # whole phrase only
        ("SuperSociété Fictive SA", "SuperSociété Fictive SA"),  # never inside a word
        ("Société Fictive SA Société Fictive SA", "entreprise entreprise"),
    ],
)
def test_a_company_name_is_set_aside_as_one_phrase(text: str, shown: str) -> None:
    assert without_phrases(text, ["Société Fictive SA", "..."]) == shown


def test_a_company_word_used_alone_stays_a_proper_name() -> None:
    """Review of PR2 (HIGH): a company field « Harvard Google MIT Stanford » must not let a
    letter name each of its words alone."""
    vocabulary = [*SOURCE, *profile_texts(example())]
    company = ["Harvard Google MIT Stanford"]
    claim = "Diplômée de Harvard et du MIT, passée par Google, je postule."
    assert proper_name_problem(without_phrases(claim, company), vocabulary, lexicon(), known())
    named = "Je souhaite rejoindre Harvard Google MIT Stanford."
    masked = without_phrases(named, company)
    assert not proper_name_problem(masked, vocabulary, lexicon(), known())


@pytest.mark.parametrize(
    ("company", "claim"),
    [
        ("Harvard MIT", "Diplômée de Harvard/MIT, je postule."),
        ("Harvard Google MIT Stanford", "Diplômée : Harvard, Google, MIT, Stanford."),
        ("Harvard Google MIT Stanford", "Passée par Harvard (Google) MIT Stanford."),
        ("Harvard-MIT", "Diplômée de Harvard MIT et de Harvard.MIT, je postule."),
    ],
)
def test_a_company_name_does_not_match_across_other_punctuation(company: str, claim: str) -> None:
    """Second review of PR2 (LOW): between two of its words, only white space or the phrase's
    own separator; « Harvard/MIT » names two schools, not the company « Harvard MIT »."""
    vocabulary = [*SOURCE, *profile_texts(example())]
    masked = without_phrases(claim, [company])
    assert "Harvard" in masked
    assert proper_name_problem(masked, vocabulary, lexicon(), known())


@pytest.mark.parametrize(
    ("company", "text"),
    [
        ("Démo & Fils", "chez Démo & Fils"),
        ("L'Atelier Fictif", "chez L’Atelier  Fictif."),  # typographic apostrophe, two spaces
        ("Société Fictive SA", "chez Société\nFictive SA"),
        ("Fictive-Conseil", "chez Fictive-Conseil"),
        ("Fictive-Conseil", "chez Fictive Conseil"),  # white space for its own separator
    ],
)
def test_a_company_name_matches_with_its_own_separators(company: str, text: str) -> None:
    assert without_phrases(text, [company]).startswith("chez entreprise")


def test_a_job_title_after_comme_must_be_in_the_profile() -> None:
    titles = [example().titre, *(e.poste for e in example().experiences)]
    assert job_title_problem("j'ai travaillé comme directrice", titles)
    assert job_title_problem("en tant que responsable d'équipe", titles)
    assert job_title_problem("promue cheffe de rayon", titles)
    assert not job_title_problem("j'ai travaillé comme vendeuse", titles)
    assert not job_title_problem("comme prévu, en tant que telle", titles)  # no job noun


# --- levels ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "anglais C2",
        "anglais C1",
        "anglais bilingue",
        "je parle couramment anglais",
        "fluent in English",
    ],
)
def test_a_language_level_above_the_profile_is_refused(text: str) -> None:
    assert language_level_problem(text, example(), lexicon())


@pytest.mark.parametrize("text", ["anglais B2", "français courant, anglais", "français natif"])
def test_a_language_level_the_profile_holds_passes(text: str) -> None:
    assert not language_level_problem(text, example(), lexicon())


def test_a_level_without_a_language_reads_the_best_of_the_profile() -> None:
    assert not language_level_problem("langue maternelle", example(), lexicon())
    data = example_data()
    data["langues"] = [{"id": "lang-en", "langue": "Anglais", "cecrl": "B1"}]
    assert language_level_problem("bilingue", parse_profile(data), lexicon())


@pytest.mark.parametrize("text", ["experte en Excel", "CRM : niveau avancé", "Excel confirmé"])
def test_a_mastery_above_the_profile_is_refused(text: str) -> None:
    assert mastery_problem(text, example(), lexicon())


@pytest.mark.parametrize(
    "text", ["experte en techniques de vente", "négociation avancée", "une vraie expertise"]
)
def test_a_mastery_the_profile_holds_passes(text: str) -> None:
    assert not mastery_problem(text, example(), lexicon())


def test_a_mastery_claim_on_a_profile_without_levels_is_refused() -> None:
    data = example_data()
    for competence in data["competences"]:
        competence.pop("niveau", None)
    assert mastery_problem("une vraie expertise", parse_profile(data), lexicon())


# --- driving licences ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "permis", "refused"),
    [
        ("titulaire du permis B", ["B"], False),
        ("permis de conduire", ["B"], False),
        ("permis C et CE", ["B"], True),
        ("permis poids lourd", ["B"], True),
        ("permis moto", ["A2"], False),
        ("permis moto", ["B"], True),
        ("permis de conduire", [], True),
        ("permis B", [], True),
    ],
)
def test_a_licence_the_profile_lacks_is_refused(
    text: str, permis: list[str], refused: bool
) -> None:
    data = example_data()
    data["permis"] = permis
    assert licence_problem(text, parse_profile(data), lexicon().permis) is refused


# --- through the check -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "category"),
    [
        (f"{BASE}, en Pythоn.", "(alphabet)"),
        (f"{BASE}, fort de dix ans d'expérience.", "(nombre)"),
        (f"{BASE}, après trois ans chez Google.", "(nom propre)"),
        (f"{BASE}, comme directrice.", "(poste)"),
        (f"{BASE}, en anglais bilingue.", "(niveau de langue)"),
        (f"{BASE}, experte en Excel.", "(niveau de compétence)"),
        (f"{BASE}, avec le permis poids lourd.", "(permis)"),
    ],
)
def test_a_rewording_names_the_category_never_the_words(text: str, category: str) -> None:
    problems = rewording(text)
    assert any(
        category in problem and problem.startswith(f"reformulations.{R1}") for problem in problems
    )
    for word in ("Pythоn", "dix", "Google", "directrice", "bilingue", "Excel", "poids"):
        assert all(word not in problem for problem in problems)


@pytest.mark.parametrize(
    ("text", "category"),
    [
        ("Ancienne directrice commerciale chez Google, je postule.", "(nom propre)"),
        ("Dix-sept clients par heure.", "(nombre)"),
        ("J'ai été embauchée comme manager.", "(poste)"),
        ("Je parle anglais C2.", "(niveau de langue)"),
        ("Py​thon.", "(alphabet)"),
    ],
)
def test_a_letter_names_the_category_never_the_words(text: str, category: str) -> None:
    problems = letter(f"Madame,\n\n{text}\n\n{{{{identite.nom}}}}")
    assert any(category in problem and problem.startswith("lettre : ") for problem in problems)


def test_the_letter_and_rewordings_are_rendered_as_checked() -> None:
    """NFKC: what the check read is what the PDF prints (a full-width word is plain ASCII)."""
    text, _report = check_letter(
        example(),
        CvRequest(document="lettre", lettre_texte="Ｅｘｃｅｌ, {{identite.nom}}"),
        lexicon(),
    )
    assert text == "Excel, {{identite.nom}}"
    request = CvRequest(
        document="cv_ats",
        selection=("exp-boutique", R1),
        reformulations={R1: f"{BASE}, Ｅｘｃｅｌ."},
    )
    content, _ = check_cv(example(), request, lexicon())
    assert content.experiences[0][1] == (f"{BASE}, Excel.",)
