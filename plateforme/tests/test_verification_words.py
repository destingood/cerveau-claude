"""Numbers written in words, in French and in English (core.verification.words, B34)."""

from __future__ import annotations

import ast
import sys
from decimal import Decimal
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from core.verification.words import word_numbers

UNITS = "zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze"
UNITS += " seize dix-sept dix-huit dix-neuf"
FRENCH_UNITS = UNITS.split()
FRENCH_TENS = ["", "", "vingt", "trente", "quarante", "cinquante", "soixante"]


def below_hundred(n: int) -> str:
    if n < 20:
        return FRENCH_UNITS[n]
    if n < 70:
        tens, unit = divmod(n, 10)
        if unit == 0:
            return FRENCH_TENS[tens]
        link = " et " if unit == 1 else "-"
        return f"{FRENCH_TENS[tens]}{link}{FRENCH_UNITS[unit]}"
    if n < 80:
        return "soixante et onze" if n == 71 else f"soixante-{FRENCH_UNITS[n - 60]}"
    return "quatre-vingts" if n == 80 else f"quatre-vingt-{FRENCH_UNITS[n - 80]}"


def below_thousand(n: int) -> str:
    hundreds, rest = divmod(n, 100)
    words = [] if hundreds == 0 else [f"{FRENCH_UNITS[hundreds]} cent"]
    if hundreds == 1:
        words = ["cent"]
    if rest or not words:
        words.append(below_hundred(rest))
    return " ".join(words)


def french(n: int) -> str:
    """The French words of ``n`` (traditional spelling, below 10^12)."""
    if n == 0:
        return "zéro"
    words: list[str] = []
    for size, singular in ((10**9, "milliard"), (10**6, "million")):
        count, n = divmod(n, size)
        if count:
            words.append(f"{below_thousand(count)} {singular}{'s' if count > 1 else ''}")
    thousands, n = divmod(n, 1000)
    if thousands:
        words.append("mille" if thousands == 1 else f"{below_thousand(thousands)} mille")
    if n:
        words.append(below_thousand(n))
    return " ".join(words)


@given(st.integers(0, 999_999_999_999))
def test_any_french_number_in_words_reads_back(n: int) -> None:
    text = french(n)
    (found,) = word_numbers(f"soit {text} euros")
    assert found.readings[0][0] == n, text
    assert f"soit {text} euros"[found.start : found.end] == text


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("soixante-dix-sept", 77),
        ("quatre-vingt-dix-neuf", 99),
        ("septante-cinq", 75),
        ("huitante", 80),
        ("octante-deux", 82),
        ("nonante-neuf", 99),
        ("vingt-et-un", 21),  # 1990 spelling
        ("deux cents", 200),
        ("one", 1),
        ("twenty-five", 25),
        ("one hundred and five", 105),
        ("one thousand two hundred thirty-four", 1234),
        ("seven million", 7_000_000),
    ],
)
def test_spellings(text: str, value: int) -> None:
    (found,) = word_numbers(text)
    assert found.readings[0][0] == value


@pytest.mark.parametrize(
    ("text", "values"),
    [
        ("deux virgule cinq", ["2.5"]),
        ("zéro virgule zéro cinq", ["0.05"]),
        ("douze virgule trente-quatre", ["12.34"]),
        ("two point five", ["2.5"]),
        ("deux virgule cinq millions", ["2500000"]),
        ("deux billions", ["2000000000", "2000000000000"]),  # English, French
    ],
)
def test_decimals_and_billions(text: str, values: list[str]) -> None:
    (found,) = word_numbers(text)
    assert [value for value, _ in found.readings] == [Decimal(v) for v in values]


def test_a_scale_rounds_and_digits_do_not() -> None:
    (millions,) = word_numbers("trois millions")
    assert millions.readings == ((Decimal(3_000_000), Decimal(500_000)),)
    assert millions.large
    (hundreds,) = word_numbers("deux cents")
    assert hundreds.readings == ((Decimal(200), Decimal("0.5")),)
    assert not hundreds.large


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("des millions d'euros", []),  # a scale never starts a number
        ("deux trois", ["deux", "trois"]),  # the grammar of a number breaks
        ("vingt et", ["vingt"]),
        ("cent cent", ["cent", "cent"]),
        ("trois\nmillions", ["trois"]),  # not across a line
        ("at one point", ["one"]),
        ("un fonds neuf", ["un", "neuf"]),
    ],
)
def test_where_a_number_ends(text: str, found: list[str]) -> None:
    assert [text[n.start : n.end] for n in word_numbers(text)] == found


def test_the_module_needs_the_standard_library_only() -> None:
    """The plugin's hooks run under ``python -I -S``: they may import this module."""
    source = Path(__file__).parents[1] / "core" / "verification" / "words.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    imported = {
        alias.name.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    } | {
        (node.module or "").split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.level == 0
    }
    assert imported <= sys.stdlib_module_names | {"__future__"}
