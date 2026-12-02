"""The R1 trace: each number and date of a draft with its origin (core.verification.trace)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from core.verification.figures import amount, count, fx_rate, percent, plain
from core.verification.trace import Evidence, ToolOutput, Traced, tool_output, trace
from core.verification.user_said import UserSaid

NOW = "2026-10-18T15:00+02:00"
REPORT = ToolOutput(
    call="performance_report#1",
    tool="performance_report",
    figures=(
        percent("mesures/twr", 0.088),
        percent("mesures/volatilite", -0.0548),  # a negative figure, for the signs
        amount("valeurs/frais_eur", Decimal("-60"), "EUR"),
        amount("valeurs/finale", Decimal("4833.42"), "EUR"),
        fx_rate("taux/USD", 1.175, "USD"),
        count("periode/seances", 3, "séances"),
    ),
    texts=("2025-01-01", "2025-12-31"),
)
EVIDENCE = Evidence(
    [("question", "Quelle performance ?"), ("date du jour", NOW), ("source [1]", "12 %")],
    [REPORT],
)


def rows(draft: str, evidence: Evidence = EVIDENCE) -> list[Traced]:
    return trace(draft, evidence)


def origins(draft: str, evidence: Evidence = EVIDENCE) -> list[str | None]:
    return [row.origin if row.traced else None for row in rows(draft, evidence)]


@pytest.mark.parametrize(
    ("draft", "origin"),
    [
        ("TWR de 8,80 %", "performance_report#1 › mesures/twr"),
        ("TWR de 8,8 %", "performance_report#1 › mesures/twr"),  # the value, rounded
        ("valeur finale de 4 833,42 €", "performance_report#1 › valeurs/finale"),
        ("valeur finale de 4 833,42", "performance_report#1 › valeurs/finale"),
        ("un taux de 1,175 USD", "performance_report#1 › taux/USD"),
        ("sur trois séances, soit 3 séances", "performance_report#1 › periode/seances"),
        ("un taux de 12 %", "source [1]"),
    ],
)
def test_a_number_traces_to_its_figure(draft: str, origin: str) -> None:
    assert origins(draft) == [origin]


@pytest.mark.parametrize(
    "draft",
    [
        "TWR de 0,088",  # a fraction without % is not the percentage figure
        "valeur finale de 4 833,42 USD",  # another currency
        "TWR de 8,81 %",
        "TWR de 7 %",  # 9 % would be 8,80 % rounded
        "1 175 USD",  # 1,175 of a figure display is never read 1175
        "4 options",  # a small count is checked too (units other than % and currencies are not)
    ],
)
def test_a_number_without_support(draft: str) -> None:
    assert origins(draft) == [None]
    assert not rows(draft)[0].contrary


@pytest.mark.parametrize(
    "draft",
    [
        "volatilité de -5,48 %",
        "volatilité de −5,48 %",
        "une baisse de 5,48 %",
        "un recul de 5,48 % sur l'année",
        "frais de 60,00 €",  # a cost is a down word
        "frais de -60,00 €",
        "TWR de 8,80 %",
        "TWR de +8,80 %",
        "une hausse de 8,80 %",
    ],
)
def test_the_sign_agrees(draft: str) -> None:
    assert all(row.traced for row in rows(draft))


@pytest.mark.parametrize(
    ("draft", "origin"),
    [
        ("volatilité de 5,48 %", "performance_report#1 › mesures/volatilite"),
        ("volatilité de +5,48 %", "performance_report#1 › mesures/volatilite"),
        ("une hausse de 5,48 %", "performance_report#1 › mesures/volatilite"),
        ("TWR de -8,80 %", "performance_report#1 › mesures/twr"),
        ("frais de +60,00 €", "performance_report#1 › valeurs/frais_eur"),
    ],
)
def test_the_contrary_sign_is_not_traced(draft: str, origin: str) -> None:
    (row,) = rows(draft)
    assert (row.traced, row.contrary, row.origin) == (False, True, origin)


def test_a_down_word_against_a_positive_figure_is_contrary() -> None:
    """B92: « a baissé de 8,80 % » says -8,80 % when the figure is +8,80 % (it was a known
    limit of B35): only a figure that names a loss or a cost may be given as a magnitude."""
    (row,) = rows("le TWR a baissé de 8,80 %")
    assert (row.traced, row.contrary, row.origin) == (
        False,
        True,
        "performance_report#1 › mesures/twr",
    )


LOSSES = ToolOutput(
    call="risk_report#1",
    tool="risk_report",
    figures=(
        percent("drawdown/maximum", 0.151),  # a tool that gives the drawdown as a magnitude
        amount("var/historique/99/1/eur", Decimal("23456.78"), "EUR"),
        amount("valeurs/frais_courtage", Decimal("60"), "EUR"),
        amount("impots/prelevement", Decimal("128.40"), "EUR"),
        amount("FICT-A/cloture", Decimal("182.40"), "EUR"),
        percent("mesures/gain", 0.05),
    ),
)


@pytest.mark.parametrize(
    "draft",
    [
        "une perte de 15,10 %",  # a drawdown
        "une perte potentielle de 23 456,78 €",  # a VaR
        "60,00 € de frais de courtage",  # a cost
        "un impôt qui fait perdre 128,40 €",
        "FICT-A a reculé à 182,40 €",  # a level after « à » takes no sign from the words
        "FICT-A has dropped to 182,40 €",
    ],
)
def test_a_down_word_against_a_loss_a_cost_or_a_level_agrees(draft: str) -> None:
    """B92: a loss or a cost is often given as a magnitude, and « à 182,40 € » is a level."""
    found = rows(draft, Evidence([], [LOSSES]))
    assert found and all(row.traced for row in found)


@pytest.mark.parametrize(
    "draft",
    ["FICT-A a reculé de 182,40 €", "un gain en baisse de 5 %", "FICT-A a reculé à -182,40 €"],
)
def test_a_down_word_or_a_minus_against_another_positive_figure_is_contrary(draft: str) -> None:
    (row,) = rows(draft, Evidence([], [LOSSES]))
    assert row.contrary


def test_years_and_dates_trace_to_the_tool_texts() -> None:
    found = rows("Du 1er janvier 2025 au 31/12/2025, TWR de 8,80 % en 2025.")
    assert [(row.kind, row.origin) for row in found] == [
        ("date", "performance_report#1"),
        ("date", "performance_report#1"),
        ("nombre", "performance_report#1 › mesures/twr"),
        ("nombre", "performance_report#1"),
    ]
    assert origins("en 2027") == [None]
    assert [row.kind for row in rows("le 12/03/2025")] == ["date"]
    assert origins("le 12/03/2025") == [None]


def test_the_date_of_the_day_is_evidence() -> None:
    found = rows("Au 18/10/2026 à 15 h, en octobre 2026, le 18 octobre.")
    assert [(row.kind, row.origin) for row in found] == [
        ("date", "date du jour"),
        ("heure", "date du jour"),
        ("mois", "date du jour"),
        ("jour", "date du jour"),
    ]
    assert origins("à 13 h") == [None]  # no time zone is converted


def test_the_first_evidence_wins() -> None:
    first = Evidence([("question", "8,80 % en 2025")], [REPORT])
    assert origins("8,80 % en 2025", first) == [
        "performance_report#1 › mesures/twr",
        "performance_report#1",
    ]
    later = ToolOutput(call="t#2", tool="t", texts=("2025-01-01",))
    assert origins("le 01/01/2025", Evidence([], [later, REPORT])) == ["t#2"]


def test_citations_and_markers_are_not_numbers() -> None:
    assert rows("TWR de 8,80 % [1, 2] [VERIFICATION REQUIRED].")[0].text.strip() == "8,80 %"
    assert len(rows("TWR de 8,80 % [1, 2].")) == 1


def test_tool_output_splits_figures_and_texts() -> None:
    payload = {
        "mesures": {"twr": percent("mesures/twr", 0.088).model_dump()},
        "periode": {"debut": "2025-01-01", "jours": [364]},
        "2025": "année",
        "complet": True,
    }
    output = tool_output("performance_report#1", "performance_report", payload)
    assert [f.id for f in output.figures] == ["mesures/twr"]
    assert output.texts == ("2025-01-01", "364", "2025", "année")


RISK = ToolOutput(
    call="risk_report#1",
    tool="risk_report",
    figures=(
        percent("var/historique/99/1/confiance", 0.99),
        amount("var/historique/99/1/eur", Decimal("23456.78"), "EUR"),
        amount("var/historique/99/1/cvar_eur", Decimal("31002.40"), "EUR"),
        percent("volatilite/annualisee", 0.1432),
        plain("volatilite/garch/beta", 0.912, "coefficient", 3),
        amount("total_eur", Decimal("7412.35"), "EUR"),
    ),
    texts=("Le CAC 40 a clôturé à 7 412,35 points.",),
)
METRICS = Evidence([("source [1]", "une volatilité implicite de 18 %")], [RISK, REPORT])


def metric_origins(draft: str) -> list[str | None]:
    return [row.origin if row.traced else None for row in trace(draft, METRICS, metrics=True)]


@pytest.mark.parametrize(
    ("draft", "origin"),
    [
        ("La VaR à 99 % : 23 456,78 €", ["risk_report#1 › var/historique/99/1/confiance"]),
        ("la CVaR est de 31 002,40 €", ["risk_report#1 › var/historique/99/1/cvar_eur"]),
        ("14,32 % de volatilité", ["risk_report#1 › volatilite/annualisee"]),
        ("un TWR de 8,80 %", ["performance_report#1 › mesures/twr"]),
    ],
)
def test_a_metric_traces_to_a_figure_of_that_metric(draft: str, origin: list[str]) -> None:
    assert metric_origins(draft)[: len(origin)] == origin
    assert all(metric_origins(draft))


@pytest.mark.parametrize(
    "draft",
    [
        "la volatilité est de 18 %",  # a page
        "la VaR est de 7 412,35 €",  # a text leaf, and a figure of no metric
        "la VaR est de 31 002,40 €",  # a CVaR
        "la volatilité GARCH vaut 0,912",  # a beta of the GARCH model
        "la volatilité est de 8,80 %",  # the TWR of another call
    ],
)
def test_a_metric_from_a_text_or_another_metric_is_not_traced(draft: str) -> None:
    """B1.1, G-1: with ``metrics``, a computed metric comes from its own figure only."""
    assert metric_origins(draft)[-1] is None
    assert origins(draft, METRICS)[-1] is not None  # without the option, as before


def test_the_user_words_support_a_number_written_the_same_way() -> None:
    said = UserSaid.of_texts(
        ["J'ai 25 000 € sur mon livret depuis le 3 décembre 2024, je perds 2 %."]
    )
    found = trace(
        "Tes 25 000 € depuis le 3 décembre 2024 ; une perte de 2 % ; TWR de 8,80 %.",
        EVIDENCE,
        said=said,
    )
    assert [(row.text, row.origin, row.user) for row in found] == [
        ("25 000 €", "utilisateur", True),
        ("3 décembre 2024", "utilisateur", True),
        ("2 %", "utilisateur", True),
        ("8,80 %", "performance_report#1 › mesures/twr", False),
    ]


@pytest.mark.parametrize(
    "draft",
    [
        "Tes 25 k€",  # another scale
        "Tes 25 000",  # another form
        "Tes 25 001 €",
        "Une hausse de 2 %",  # the contrary sign
        "Ta VaR de 25 000 €",  # never a metric
        "Le 4 décembre 2024",
        "TWR de -8,80 %",  # a source contradicts it: still contrary
    ],
)
def test_the_user_words_support_nothing_else(draft: str) -> None:
    said = UserSaid.of_texts(
        ["J'ai 25 000 € sur mon livret depuis le 3 décembre 2024, je perds 2 %, -8,80 %."]
    )
    rows = trace(draft, EVIDENCE, metrics=True, said=said)
    assert not any(row.traced for row in rows)


@pytest.mark.parametrize(
    ("message", "draft"),
    [
        ("J'ai vingt-cinq mille euros sur mon livret.", "Tes 25 000 €"),  # B360: in words
        ("J'ai 25000 euros sur mon livret.", "Tes 25 000 €"),  # the same value and rounding
        ("Mon budget est de 3 millions €.", "Ton budget de trois millions d'euros"),
    ],
)
def test_the_user_figure_is_the_same_claim_however_written(message: str, draft: str) -> None:
    (row,) = trace(draft, EVIDENCE, said=UserSaid.of_texts([message]))
    assert (row.origin, row.user) == ("utilisateur", True)


def test_without_the_user_figures_nothing_is_theirs() -> None:
    draft = "Tes 25 000 € depuis le 3 décembre 2024"
    assert [row.origin for row in trace(draft, EVIDENCE)] == [None, None]


@given(st.integers(-(10**11), 10**11))
def test_any_amount_display_traces_back(cents: int) -> None:
    figure = amount("valeurs/x", Decimal(cents) / 100, "EUR")
    known = Evidence([], [ToolOutput(call="t#1", tool="t", figures=(figure,))])
    assert origins(f"montant de {figure.display}", known) == ["t#1 › valeurs/x"]


@given(st.integers(-(10**6), 10**6))
def test_any_percentage_display_traces_back_and_its_opposite_is_contrary(ppm: int) -> None:
    figure = percent("mesures/x", ppm / 10**6)
    known = Evidence([], [ToolOutput(call="t#1", tool="t", figures=(figure,))])
    assert origins(f"mesure de {figure.display}", known) == ["t#1 › mesures/x"]
    shown = figure.display.removeprefix("-")
    assume(any(ch in "123456789" for ch in shown))
    opposite = f"+{shown}" if figure.display.startswith("-") else f"-{shown}"
    (row,) = rows(f"mesure de {opposite}", known)
    assert row.contrary


def test_a_utc_time_of_a_tool_traces_to_its_time_in_paris() -> None:
    """B93: a source 18:00Z supports « 19 h » in winter, never « 19 h UTC »."""
    feed = Evidence([], [ToolOutput(call="t#1", tool="t", texts=("2026-11-25T18:00:00Z",))])
    assert origins("à 19 h", feed) == ["t#1"]
    assert origins("à 18 h UTC", feed) == ["t#1"]
    assert origins("à 18 h", feed) == ["t#1"]  # as written, as before
    assert origins("à 19 h UTC", feed) == [None]
    assert origins("à 20 h", feed) == [None]
    assert origins("le 25/11/2026 à 19:00", feed) == ["t#1", "t#1"]


def test_a_day_in_words_traces_to_its_date() -> None:
    known = Evidence([], [ToolOutput(call="t#1", tool="t", texts=("2026-03-01",))])
    assert [(row.kind, row.origin) for row in rows("le premier mars 2026", known)] == [
        ("date", "t#1")
    ]
    assert origins("le deux mars 2026", known) == [None]


def test_a_duration_traces_to_a_duration() -> None:
    """B93: « réunion de 2 h » is a duration of 120 minutes, which « 2 heures » gives."""
    hours = Evidence([("source [1]", "une réunion de 2 heures")])
    assert [(r.kind, r.origin) for r in rows("une réunion de 2 h", hours)] == [
        ("duree", "source [1]")
    ]
    minutes = Evidence([("source [1]", "un trajet de 120 minutes")])
    assert origins("pendant 2 h", minutes) == ["source [1]"]
    (alone,) = rows("pendant 2 h", Evidence())
    assert (alone.kind, alone.traced) == ("duree", False)
    clock = Evidence([("source [1]", "ouverture à 2 h")])
    assert origins("pendant 2 h", clock) == [None]  # a clock time is no duration
    assert origins("le train de 2 h", clock) == ["source [1]"]  # « de 2 h » may be either
    assert [r.kind for r in rows("à 2 h", Evidence())] == ["heure"]


@pytest.mark.parametrize("split", ["\n", "\t", "\r\n"])
def test_a_number_split_by_a_line_break_is_refused(split: str) -> None:
    """Review of B360, finding 1: never two numbers, whatever the sources hold."""
    known = Evidence([("source [1]", "12 positions ; frais : 500 €")])
    rows = trace(f"Ton PEA vaut 12{split}500 €.", known)
    assert [row.origin for row in rows] == [None, None]
    assert [row.origin for row in trace("12 positions, 500 €", known)] == ["source [1]"] * 2
