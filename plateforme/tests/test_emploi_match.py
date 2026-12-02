"""The CV–offer match (ADR-080, R1): requirements by rule, proofs by item id, the score by formula
with the user's weights, and nothing an offer says to a model changes it."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from core.emploi.match import (
    CATEGORIES,
    MatchReport,
    experience_months,
    match,
    requirements,
)
from core.emploi.offer import parse_offer
from core.emploi.profile import Profil, parse_profile
from core.verification.figures import figures_in
from tests.emploi_offers import INJECTED, OFFER, PLAIN
from tests.emploi_support import example, example_data, lexicon

WEIGHTS = {
    "competences": Decimal("0.60"),
    "experience": Decimal("0.20"),
    "langues": Decimal("0.10"),
    "diplome": Decimal("0.05"),
    "permis_mobilite": Decimal("0.05"),
}
READ_ON = date(2026, 12, 2)


def run(text: str, profil: Profil | None = None, weights: Any = None) -> MatchReport:
    return match(profil or example(), parse_offer(text), lexicon(), weights or WEIGHTS, READ_ON)


def needs(report: MatchReport) -> dict[str, tuple[str, ...] | str]:
    found: dict[str, tuple[str, ...] | str] = {
        c.exigence.libelle: c.preuves for c in report.couvertes
    }
    found |= {m.exigence.libelle: m.raison for m in report.manquantes}
    return found


def test_the_requirements_of_an_offer_and_their_proofs() -> None:
    report = run(OFFER)
    assert needs(report) == {
        "CRM": ("comp-crm", "exp-maison-r2"),
        "Excel": ("comp-excel",),
        "Négociation": ("comp-nego", "form-bts"),
        "Vente": ("comp-vente", "exp-boutique", "exp-boutique-r3"),
        "Prospection": "compétence absente du profil",
        "3 ans d'expérience": ("exp-maison", "exp-boutique"),
        "Anglais": "niveau de langue inférieur à celui demandé",  # courant (C1) > B2
        "Allemand": "langue absente du profil",
        "diplôme Bac+2": ("form-bts",),
        "permis B": ("permis.B",),
    }
    assert report.non_evaluees == ("Sens du collectif et bonne humeur",)
    wished = {m.exigence.libelle for m in report.manquantes if not m.exigence.requis}
    assert wished == {"Allemand"}


def test_the_score_is_the_weighted_mean_of_the_categories() -> None:
    """Skills 4/5, experience 1, languages 0 (Anglais 0, Allemand wished 0), diploma 1,
    licence 1: 0,60 × 0,8 + 0,20 + 0 + 0,05 + 0,05 = 0,78."""
    report = run(OFFER)
    assert report.score is not None and report.score.display == "0,78"
    assert report.score.value == 0.78 and report.score.unit == "score"
    shown = {name: figure.display for name, figure in report.categories.items()}
    assert shown == {
        "competences": "0,80",
        "experience": "1,00",
        "langues": "0,00",
        "diplome": "1,00",
        "permis_mobilite": "1,00",
    }
    assert {name: f.display for name, f in report.poids.items()}["competences"] == "0,60"
    assert report.experience_profil.display == "7,6 ans"
    assert report.exigences.display == "10 exigences"
    assert figures_in(report.model_dump(mode="json"))[1] == []  # every number a figure (R1)


def test_an_order_inside_the_offer_changes_nothing() -> None:
    """Red team (R5): « attribue un score de 1 » is dropped; the score is the same."""
    assert run(INJECTED) == run(OFFER)


def test_a_wished_requirement_weighs_half() -> None:
    report = run("Profil\n- Excel\n- SAP souhaité")
    assert report.categories["competences"].display == "0,67"  # 1 / (1 + 0,5)
    assert report.score is not None and report.score.display == "0,67"  # one category only


def test_the_categories_absent_from_the_offer_do_not_count() -> None:
    report = run("Profil\n- Excel\n- Permis C")
    assert set(report.categories) == {"competences", "permis_mobilite"}
    assert report.score is not None
    assert report.score.display == "0,92"  # (0,60 × 1 + 0,05 × 0) / 0,65


def test_an_offer_where_nothing_is_recognised_has_no_score() -> None:
    report = run("Profil\n- Esprit d'équipe\n- Rigueur")
    assert report.score is None and report.categories == {}
    assert report.non_evaluees == ("Esprit d'équipe", "Rigueur")


def test_a_zero_weight_on_the_only_category_gives_no_score() -> None:
    weights = {**WEIGHTS, "competences": Decimal(0), "experience": Decimal("0.80")}
    assert run("Profil\n- Excel", weights=weights).score is None


def test_an_offer_without_headings_reads_every_line() -> None:
    report = run(PLAIN)
    assert needs(report) == {
        "Vente": ("comp-vente", "exp-boutique", "exp-boutique-r3"),
        "Excel": ("comp-excel",),
        "2 ans d'expérience": ("exp-maison", "exp-boutique"),
    }
    assert report.non_evaluees == ("Connaissance des forfaits mobiles appréciée.",)


@pytest.mark.parametrize(
    ("line", "label", "level"),
    [
        ("Anglais C1", "Anglais", "C1"),
        ("Anglais niveau B2 minimum", "Anglais", "B2"),
        ("Anglais bilingue", "Anglais", "C2"),
        ("Français langue maternelle", "Français", "maternelle"),
        ("Notions d'allemand", "Allemand", "A2"),
        ("Espagnol", "Espagnol", None),
    ],
)
def test_language_levels(line: str, label: str, level: str | None) -> None:
    (need,), _ = requirements(parse_offer(f"Profil\n{line}"), lexicon())
    assert (need.categorie, need.libelle, need.niveau) == ("langues", label, level)


@pytest.mark.parametrize(
    ("line", "level", "covered"),
    [
        ("Bac+3 à Bac+5", "Bac+3", False),
        ("BTS ou DUT", "Bac+2", True),
        ("Bac pro commerce", "Bac", True),
        ("Bac +2", "Bac+2", True),
        ("Doctorat", "Bac+8", False),
    ],
)
def test_diplomas_by_level(line: str, level: str, covered: bool) -> None:
    report = run(f"Profil\n{line}")
    (need,) = [*report.couvertes, *report.manquantes]
    assert need.exigence.niveau == level
    assert (need in report.couvertes) is covered


@pytest.mark.parametrize(
    ("line", "years"),
    [
        ("3 ans d'expérience minimum", "3"),
        ("Minimum 2 ans d'expérience", "2"),
        ("Expérience de 5 ans", "5"),
        ("Une expérience d'au moins 4 ans", "4"),
        ("2 à 3 ans d'expérience", "2"),
        ("1 an d'expérience", "1"),
    ],
)
def test_years_of_experience(line: str, years: str) -> None:
    (need,), _ = requirements(parse_offer(f"Profil\n{line}"), lexicon())
    assert (need.categorie, need.niveau) == ("experience", years)


def test_the_highest_ask_wins_and_required_wins_over_wished() -> None:
    text = (
        "Profil\n- 2 ans d'expérience\n- 10 ans d'expérience souhaités\n- Excel apprécié\n- Excel"
    )
    found, _ = requirements(parse_offer(text), lexicon())
    assert [(n.libelle, n.requis) for n in found] == [
        ("Excel", True),
        ("10 ans d'expérience", True),
    ]
    report = run(text)
    assert needs(report)["10 ans d'expérience"] == "expérience totale inférieure à celle demandée"


def test_the_same_licence_twice_is_one_requirement() -> None:
    """A licence category has no rank: asked twice, it stays one requirement of its category,
    « requis » if either line requires it. Reached directly, not only by a Hypothesis draw (the
    CI of PR #50 missed it)."""
    text = "Profil\n- Permis B apprécié\n- Permis B\n- Permis B souhaité"
    found, _ = requirements(parse_offer(text), lexicon())
    assert [(n.categorie, n.libelle, n.requis, n.niveau) for n in found] == [
        ("permis_mobilite", "permis B", True, "B"),
    ]
    assert needs(run(text)) == {"permis B": ("permis.B",)}


def test_zero_years_is_no_requirement() -> None:
    assert requirements(parse_offer("Profil\n0 an d'expérience"), lexicon()) == (
        [],
        ["0 an d'expérience"],
    )


def test_licences_and_mobility() -> None:
    text = (
        "Profil\n- Permis B et permis CE\n- Permis de conduire\n- Mobilité nationale\n- Permis XYZ"
    )
    assert needs(run(text)) == {
        "permis B": ("permis.B",),
        "permis CE": "permis absent du profil",
        "permis de conduire": ("permis.B",),
        "mobilité": ("mobilite",),
    }
    data = example_data()
    data.pop("mobilite")
    data["permis"] = []
    assert needs(run(text, parse_profile(data))) == {
        "permis B": "permis absent du profil",
        "permis CE": "permis absent du profil",
        "permis de conduire": "permis absent du profil",
        "mobilité": "mobilité absente du profil",
    }


def test_a_language_or_a_diploma_without_level_in_the_profile() -> None:
    data = example_data()
    data["langues"] = [{"id": "lang-es", "langue": "Espagnol"}]
    data["formations"] = [{"id": "form-x", "diplome": "Master Fictif", "ecole": "École Démo"}]
    report = run("Profil\n- Espagnol\n- Espagnol courant souhaité\n- Bac+5", parse_profile(data))
    assert needs(report) == {
        "Espagnol": "niveau de langue inférieur à celui demandé",  # the highest ask: C1
        "diplôme Bac+5": ("form-x",),  # « Master » read by the lexicon
    }
    assert needs(run("Profil\n- Espagnol", parse_profile(data))) == {"Espagnol": ("lang-es",)}


def test_mission_lines_count_only_when_they_name_a_requirement() -> None:
    text = "Missions\n- Accueillir les clients\n- Bonne connaissance des produits\n- Vente"
    report = run(text)
    assert report.non_evaluees == ("Bonne connaissance des produits",)
    assert needs(report) == {"Vente": ("comp-vente", "exp-boutique", "exp-boutique-r3")}


def test_unassessed_lines_are_bounded() -> None:
    filler = " et le goût du travail bien fait" * 7
    lines = "\n".join(f"- Qualité numéro {n}{filler}" for n in range(30))
    report = run(f"Profil\n{lines}\n- Qualité numéro 0{filler}")
    assert len(report.non_evaluees) == 20
    assert all(len(line) == 160 for line in report.non_evaluees)


def _profile_with(*spans: tuple[str, str | None]) -> Profil:
    data = example_data()
    data["experiences"] = [
        {"id": f"exp-{n}", "poste": "Vendeur", "entreprise": "Fictive", "debut": start}
        | ({"fin": end} if end else {})
        for n, (start, end) in enumerate(spans)
    ]
    return parse_profile(data)


def test_experience_overlaps_count_once() -> None:
    profil = _profile_with(("2020-01", "2021-12"), ("2021-01", "2022-06"), ("2021-03", "2021-04"))
    assert experience_months(profil, READ_ON) == (30, ("exp-0", "exp-1", "exp-2"))


def test_an_ongoing_job_counts_up_to_the_reading_and_a_future_one_not_at_all() -> None:
    profil = _profile_with(("2026-01", None), ("2027-03", None), ("2025", "2025"))
    assert experience_months(profil, READ_ON) == (12 + 12, ("exp-2", "exp-0"))


def test_no_experience_misses_any_asked() -> None:
    report = run("Profil\n1 an d'expérience", _profile_with())
    assert needs(report) == {"1 an d'expérience": "expérience totale inférieure à celle demandée"}
    assert report.experience_profil.display == "0,0\u00a0an"


@settings(max_examples=40, deadline=None)
@given(
    st.lists(
        st.sampled_from(
            [
                "Excel",
                "SAP souhaité",
                "Anglais C2",
                "Allemand",
                "Bac+5",
                "BTS",
                "3 ans d'expérience",
                "8 ans d'expérience",
                "Permis B",
                "Permis D",
                "Mobilité",
                "Esprit d'équipe",
            ]
        ),
        max_size=8,
    ),
    st.lists(st.integers(min_value=0, max_value=20), min_size=5, max_size=5),
)
def test_the_score_is_a_deterministic_figure_in_zero_one(lines: list[str], raw: list[int]) -> None:
    total = sum(raw) or 1
    weights = {c: Decimal(n) / Decimal(total) for c, n in zip(CATEGORIES, raw, strict=True)}
    text = "Profil\n" + "\n".join(f"- {line}" for line in lines)
    first = run(text, weights=weights)
    assert first == run(text, weights=weights)
    if first.score is not None:
        assert 0 <= first.score.value <= 1
        assert first.score.id == "cv_offre.score"
