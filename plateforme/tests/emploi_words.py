"""A French number in words, for the tests of the emploi checks (1990 orthography, hyphens)."""

from __future__ import annotations

UNITS = [
    "zéro",
    "un",
    "deux",
    "trois",
    "quatre",
    "cinq",
    "six",
    "sept",
    "huit",
    "neuf",
    "dix",
    "onze",
    "douze",
    "treize",
    "quatorze",
    "quinze",
    "seize",
    "dix-sept",
    "dix-huit",
    "dix-neuf",
]
TENS = {2: "vingt", 3: "trente", 4: "quarante", 5: "cinquante", 6: "soixante"}


def _below_100(n: int) -> str:
    if n < 20:
        return UNITS[n]
    tens, unit = divmod(n, 10)
    if tens in (7, 9):  # soixante-dix, quatre-vingt-dix
        head = "soixante" if tens == 7 else "quatre-vingt"
        joiner = "-et-" if tens == 7 and unit == 1 else "-"
        return f"{head}{joiner}{UNITS[10 + unit]}"
    head = "quatre-vingt" if tens == 8 else TENS[tens]
    if unit == 0:
        return "quatre-vingts" if tens == 8 else head
    joiner = "-et-" if unit == 1 and tens != 8 else "-"
    return f"{head}{joiner}{UNITS[unit]}"


def _below_1000(n: int) -> str:
    hundreds, rest = divmod(n, 100)
    if hundreds == 0:
        return _below_100(rest)
    head = "cent" if hundreds == 1 else f"{UNITS[hundreds]}-cent"
    if rest == 0:
        return head + ("s" if hundreds > 1 else "")
    return f"{head}-{_below_100(rest)}"


def in_words(n: int) -> str:
    """``n`` (0 to 999 999) in French words."""
    thousands, rest = divmod(n, 1000)
    if thousands == 0:
        return _below_1000(rest)
    head = "mille" if thousands == 1 else f"{_below_1000(thousands)}-mille"
    return head if rest == 0 else f"{head}-{_below_1000(rest)}"
