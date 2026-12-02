"""R1: numbers of a draft are read in FR and EN notations and matched against the sources."""

from __future__ import annotations

import unicodedata
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from core.verification.numbers import (
    extract_numbers,
    split_groups,
    unmatched_numbers,
    unread_figures,
)


def values(text: str) -> list[set[Decimal]]:
    return [{r.value for r in m.readings} for m in extract_numbers(text)]


def D(*numbers: str) -> set[Decimal]:
    return {Decimal(n) for n in numbers}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1 234,5", D("1234.5")),
        ("1\u00a0234\u00a0567,25", D("1234567.25")),
        ("1\u202f234", D("1234")),
        ("1\u2009234.5", D("1234.5")),
        ("1,234.5", D("1234.5")),
        ("1.234,5", D("1234.5")),
        ("1,234,567", D("1234567")),
        ("1.234.567", D("1234567")),
        ("1,234", D("1.234", "1234")),  # ambiguous alone: both readings
        ("1.234", D("1.234", "1234")),
        ("0,125", D("0.125")),
        ("1234,567", D("1234.567")),
        ("12,5", D("12.5")),
        ("2026", D("2026")),
        ("12 %", D("12", "0.12")),
        ("12,5\u00a0%", D("12.5", "0.125")),
        ("12 pour cent", D("12", "0.12")),
        ("2,5 millions", D("2500000")),
        ("2,5 Millions", D("2500000")),
        ("3 Md€", D("3000000000")),
        ("4 Mds", D("4000000000")),
        ("1.2bn", D("1200000000")),
        ("2 billions", D("2000000000", "2000000000000")),  # English, French
        ("10k", D("10000")),
        ("12 M€", D("12000000")),
        ("5 mille", D("5000")),
    ],
)
def test_french_and_english_notations(text: str, expected: set[Decimal]) -> None:
    assert values(f"soit {text} environ") == [expected]


@pytest.mark.parametrize(
    "text",
    [
        "[1]",
        "[1, 2]",
        "[3-5]",
        "<PERSONNE_12>",
        r"\<LIEU_2\>",
        "https://a.example/page/2024?id=77",
        "www.a.example/2024",
        "[lien](https://a.example/123)",
        "18/10/2026",
        "18.10.2026",
        "2026-10-18",
        "2026-10-18T12:30:00Z",
        "12:30",
        "12 h 30",
        "COVID-19",
        "H2O",
        "Q3",
        "24/7",
        "1/3",
        "3:1",
        "12 Mo",
    ],
)
def test_markers_identifiers_dates_and_urls_are_not_read(text: str) -> None:
    found = extract_numbers(f"voir {text} ici")
    assert [m.text for m in found if m.text != "12"] == []


def test_list_markers_are_not_read() -> None:
    assert [m.text for m in extract_numbers("1. premier\n  2) second 45\n3.5 %")] == [
        "45",
        "3.5 %",
    ]


def test_a_civility_is_not_a_scale() -> None:
    assert values("en 2026 M. <PERSONNE_1> a signé") == [D("2026")]


@pytest.mark.parametrize(
    ("text", "negative"),
    [("-3 %", True), ("\u22123 %", True), ("(-5)", True), ("10-20", False), ("x -2", True)],
)
def test_the_sign(text: str, negative: bool) -> None:
    assert extract_numbers(text)[-1].negative is negative


@pytest.mark.parametrize("text", ["3 options", "2 étapes", "0 erreur", "3 %", "€3", "-3"])
def test_small_counts_are_checked_too(text: str) -> None:
    """B33: a count in digits is a claim like any other; the prompt writes its own in letters."""
    assert len(unmatched_numbers(f"Il y a {text}.", ["rien"])) == 1


@pytest.mark.parametrize(
    "text",
    [
        "trois options",
        "la 2e étape",
        "1er point",
        "le 3ᵉ",
        "CAC40",
        "1. Lire",
        "M2",
        "mille mercis",  # B34: a bare word stays unread
        "l'un des fonds",
        "en deux mille vingt-six",
        "pour un euro investi",  # an article
        "des millions d'euros",  # a scale without a count
        "deux trois fois",
    ],
)
def test_words_ordinals_and_glued_numbers_are_not_read(text: str) -> None:
    assert unmatched_numbers(text, ["rien"]) == []


@pytest.mark.parametrize(
    ("text", "expected", "percent", "currency"),
    [
        ("douze pour cent", D("12", "0.12"), True, None),
        ("trois millions d'euros", D("3000000"), False, "EUR"),
        ("quatre-vingt-dix-neuf euros", D("99"), False, "EUR"),
        ("soixante et onze pour cent", D("71", "0.71"), True, None),
        ("deux virgule cinq pour cent", D("2.5", "0.025"), True, None),
        ("twelve percent", D("12", "0.12"), True, None),
        ("quatre-vingts %", D("80", "0.8"), True, None),
        ("septante-cinq pour cent", D("75", "0.75"), True, None),
        ("deux milliards", D("2000000000"), False, None),
        ("deux virgule cinq", D("2.5"), False, None),
        ("two point five million dollars", D("2500000"), False, "USD"),
        ("deux virgule cinq milliards d'euros", D("2500000000"), False, "EUR"),
        ("one hundred and five dollars", D("105"), False, "USD"),
        ("vingt et un mille euros", D("21000"), False, "EUR"),
        ("un pour cent", D("1", "0.01"), True, None),
        ("un million", D("1000000"), False, None),
    ],
)
def test_numbers_in_words_with_a_unit_are_read(
    text: str, expected: set[Decimal], percent: bool, currency: str | None
) -> None:
    """B34: a number in words is read with a percent, a currency, a scale or decimals."""
    (mention,) = extract_numbers(f"soit {text} environ")
    assert {r.value for r in mention.readings} == expected
    assert (mention.text, mention.percent, mention.currency) == (text, percent, currency)


def test_a_number_in_words_keeps_its_sign_and_its_place() -> None:
    text = "un recul de douze pour cent, puis 3 % et trois millions d'euros"
    found = extract_numbers(text)
    assert [(m.text, m.sign) for m in found] == [
        ("douze pour cent", "-"),
        ("3 %", None),
        ("trois millions d'euros", None),
    ]
    assert [text[m.start : m.end] for m in found] == [m.text for m in found]


@pytest.mark.parametrize(
    ("draft", "source"),
    [
        ("douze pour cent", "12 %"),
        ("12 %", "douze pour cent"),  # a source in words is read the same way
        ("environ quatorze pour cent", "14,32 %"),
        ("trois millions d'euros", "3 000 000 €"),
        ("deux virgule cinq pour cent", "2,5 %"),
    ],
)
def test_a_number_in_words_is_supported_like_digits(draft: str, source: str) -> None:
    assert unmatched_numbers(f"Le chiffre est {draft}.", [source]) == []


@pytest.mark.parametrize(
    ("draft", "source"),
    [
        ("douze pour cent", "13 %"),
        ("treize millions d'euros", "3 000 000 €"),
        ("douze pour cent", "12"),  # a percentage is not a bare number (B1.1)
    ],
)
def test_a_number_in_words_without_support(draft: str, source: str) -> None:
    assert [m.text for m in unmatched_numbers(f"Le chiffre est {draft}.", [source])] == [draft]


@pytest.mark.parametrize(
    ("draft", "source"),
    [
        ("12 %", "12,4 %"),  # rounded
        ("12,3 %", "12,34 %"),
        ("1,5 million", "1 512 000"),
        ("1 500 000", "1,5 million"),
        ("-3 %", "un recul de 3 %"),  # the same sign, written or said
        ("12 %", "un taux de 0,12"),
        ("1,234", "1 234"),
        ("2,1 Md€", "2 100 millions d'euros"),
        ("1.234.567", "1,234,567"),
    ],
)
def test_a_draft_number_supported_by_a_source(draft: str, source: str) -> None:
    assert unmatched_numbers(f"Le chiffre est {draft} [1].", [source]) == []


@pytest.mark.parametrize(
    ("draft", "source"),
    [
        ("12,34 %", "12,3 %"),  # more precise than the source
        ("13 %", "12,4 %"),
        ("42 000", "4 200"),
        ("1,6 million", "1 512 000"),
        ("2026", "en 2025"),
    ],
)
def test_a_draft_number_without_support(draft: str, source: str) -> None:
    assert [m.text for m in unmatched_numbers(f"Le chiffre est {draft}.", [source])] == [draft]


def test_the_question_and_several_sources_count() -> None:
    draft = "En 2026, trois sources donnent 12 % [1] et 7,5 Md€ [2]."
    sources = ["Quel taux en 2026 ?", "taux : 12 %", "budget de 7,5 milliards"]
    assert unmatched_numbers(draft, sources) == []
    assert [m.text for m in unmatched_numbers(draft, sources[1:])] == ["2026"]


@given(st.integers(0, 10**12), st.integers(0, 99))
def test_any_grouped_number_reads_back(integer: int, cents: int) -> None:
    english = f"{integer:,}.{cents:02d}"
    french = english.replace(",", "\u202f").replace(".", ",")
    expected = Decimal(f"{integer}.{cents:02d}")
    for text in (english, french):
        assert expected in values(f"total {text} euros")[0]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("10'000'000", D("10000000")),
        ("10’000’000,50", D("10000000.50")),
        ("10 000 000", D("10000000")),  # figure space
        ("10 000", D("10000")),  # hair space
        ("**1**0 000", D("10000")),
        ("1​00", D("100")),  # zero-width space
        ("1­234", D("1234")),  # soft hyphen
        ("`12`,5", D("12.5")),
        ("10⁶", D("106")),  # never 10
    ],
)
def test_one_number_is_never_read_as_pieces(text: str, expected: set[Decimal]) -> None:
    """B1.1, G-1: grouping, invisible characters and emphasis do not split a number."""
    assert values(f"soit {text} environ") == [expected]


def test_a_split_number_keeps_its_written_text_and_place() -> None:
    text = "soit **1**0 000 € environ"
    (mention,) = extract_numbers(text)
    assert mention.text == "1**0 000 €" == text[mention.start : mention.end]
    assert values("**12** %") == [D("12", "0.12")]  # the percent sign stays with its number


@pytest.mark.parametrize(
    "text",
    ["Étape 2 :", "phase 3", "section 4", "au chapitre 5", "étapes 2 et 3", "Step 1", "option 2"],
)
def test_labels_are_not_read(text: str) -> None:
    """B1.1, G-10: « Étape 2 » names a part of the answer, it claims nothing."""
    assert unmatched_numbers(f"{text} relire le texte.", ["rien"]) == []


@pytest.mark.parametrize(
    "text", ["article 1240", "phase 3 000 €", "section 4 %", "étape 2,5", "2 étapes"]
)
def test_numbers_near_a_label_word_stay_checked(text: str) -> None:
    assert len(unmatched_numbers(f"Voir {text} ici.", ["rien"])) == 1


@pytest.mark.parametrize(
    ("draft", "source"),
    [
        ("0 Md€", "300 millions d'euros"),  # a zero needs a zero
        ("0 €", "0,4 €"),
        ("0,0 %", "0,04 %"),
        ("1", "0,87"),  # a rounding to another order of magnitude
        ("0,1 %", "0,06 %"),
        ("1 Md€", "520 millions"),
        ("0,031 %", "0.031"),  # a fraction is not a percentage
        ("100 %", "1"),  # nor an integer a fraction
        ("12", "12 %"),  # nor a percentage a bare number
    ],
)
def test_rounding_and_readings_keep_the_magnitude(draft: str, source: str) -> None:
    """B1.1, G-1: the tolerance of a rounding never reaches another order of magnitude."""
    assert [m.text for m in unmatched_numbers(f"Soit {draft} ici.", [source])] == [draft]


@pytest.mark.parametrize(
    ("draft", "source"),
    [
        ("0 Md€", "0 €"),
        ("10 %", "9,62 %"),  # half a unit is 5 % of the draft: still a rounding
        ("1,0", "0,96"),
        ("3,1 %", "0,031"),
        ("1 Md€", "1,2 milliard"),
    ],
)
def test_roundings_that_keep_the_magnitude(draft: str, source: str) -> None:
    assert unmatched_numbers(f"Soit {draft} ici.", [source]) == []


# --- B360: digit groups split by any space, and figures the reader does not read -------------


@pytest.mark.parametrize("space", [" ", " ", " ", " ", " ", " ", " ", "　"])
def test_any_horizontal_space_groups_digits(space: str) -> None:
    """Review of B360, finding 1: « 25 000 € » with an en space was read as 25 and 000 €."""
    assert values(f"Ton solde est de 25{space}000 €.") == [D("25000")]


@pytest.mark.parametrize("split", ["\n", "\t", "\r\n", " ", "\n\n"])
def test_a_group_split_by_a_line_break_is_marked(split: str) -> None:
    text = f"Ton PEA vaut 12{split}500 €."
    [(start, end)] = split_groups(text)
    assert text[start:end] == f"12{split}500"
    assert split_groups("Ton PEA vaut 12 500 € ; 2024\n2025 ; 1,5\n500") == []


@pytest.mark.parametrize(
    ("text", "unread"),
    [
        ("Loyer:850€", ["850€"]),
        ("Prix :25000 €", ["25000", "€"]),
        ("x:25000", ["25000"]),
        ("2500/mois", ["2500"]),
        ("1/3 de ton capital", ["1", "3"]),
        ("soit EUR25000 ou USD1000", ["25000", "1000"]),
        ("Total : ③⓪⓪ €", ["③⓪⓪", "€"]),
        ("Ⅻ mois", ["Ⅻ"]),
        ("les montants en €", ["€"]),
    ],
)
def test_a_figure_the_reader_skips_is_listed(text: str, unread: list[str]) -> None:
    assert unread_figures(text) == unread


@pytest.mark.parametrize(
    "text",
    [
        "Étape 2 : la VaR à 99 % est de 23 456,78 €.",
        "COVID-19, H2O, Q3, le 1er, ADR-076 [1], <PERSONNE_1>, https://x.y/a1/2",
        "Au 26/11/2026 à 18 h 35, pendant 2 h, ton portefeuille vaut 1 254 300,00 €.",
        "$3, 3 $, 2,500,000.00 $, Gain=2500€, douze pour cent, trois millions d'euros",
        "1. un point\n2. un autre",
    ],
)
def test_what_the_reader_reads_or_leaves_out_on_purpose_is_not_unread(text: str) -> None:
    assert unread_figures(text) == []


# --- second review of B360 (02/12/2026): two numbers that nothing visible separates ------------

HIDDEN_GAPS = [
    "[](a)",
    "![](a)",
    "[](5)",
    "<b></b>",
    "<span></span>",
    "<span title=3></span>",
    "<!-- -->",
    "<!-- 3 -->",
    "&zwnj;",
    "&#8203;",
    "&nbsp;",
    "<br>",
    "\\",
    "\\\\",
    "\u0301",  # combining acute accent (Mn)
    "\u0903",  # spacing combining mark (Mc)
    "\u20dd",  # enclosing circle (Me)
    "\x01",  # C0 control
    "\x7f",
    "^",  # modifier symbols (Sk)
    "´",
    "¨",
    "\ue000",  # private use
]


@pytest.mark.parametrize("gap", HIDDEN_GAPS)
def test_review2_two_numbers_that_nothing_visible_separates_are_unread(gap: str) -> None:
    """Second review, finding 1: « 12<b></b>500 € » shows 12500 € but was read as 12 and 500 €."""
    text = " ".join(f"Ton PEA vaut 12{gap}500 €.".split())
    assert unread_figures(text) == [f"12{' '.join(gap.split())}500"]


def test_review2_a_link_split_across_digits_is_unread() -> None:
    assert unread_figures("Ton PEA vaut 12[5](a)00 €.") == ["12[5", "5](a)00"]


def test_review2_no_hidden_character_lets_two_numbers_pass_for_one() -> None:
    """The review's scan (``scan_split.py``): every combining mark, control, format, modifier
    symbol or private character between two digit groups."""
    hidden = {"Mn", "Mc", "Me", "Cc", "Cf", "Sk"}
    private = [0xE000, 0xF8FF, 0xF0000, 0x10FFFD]  # 137 468 private characters: one per edge
    for code in [*range(0x110000), *private]:
        ch = chr(code)
        if (unicodedata.category(ch) not in hidden and code not in private) or ch.isspace():
            continue
        text = f"Ton PEA vaut 12{ch}500 €."
        assert unread_figures(text) or values(text) == [D("12500")], f"U+{code:04X}"


@pytest.mark.parametrize(
    "text",
    [
        "Ton PEA vaut 12 500 €, à 1,5 % sur 10-15 ans, voir [1][2].",
        "**1**0 000 € ; [la page](https://x.y/2024) ; <b>12</b> 500 ; 12 h 30",
        "Le 02/12/2026, 2026-12-02.",
    ],
)
def test_review2_numbers_kept_apart_by_something_visible_stay_read(text: str) -> None:
    assert unread_figures(text) == []
