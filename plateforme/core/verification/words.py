"""Numbers written in words, in French and in English (B34, R1).

``word_numbers`` finds each run of number words in a text and gives its value: French from
``zéro`` to ``neuf cent quatre-vingt-dix-neuf milliards…`` (hyphens or spaces, ``et`` in ``vingt
et un`` and ``soixante et onze``, ``soixante-dix``, ``quatre-vingt(s)``, ``septante``,
``huitante``, ``octante``, ``nonante``, ``virgule`` for the decimals: ``deux virgule cinq``) and
English from ``zero`` to ``billion`` (``and`` after ``hundred``, ``point`` then digits: ``two point
five``). ``billion`` gives both readings, as in ``numbers.py``: 10^9 in English, 10^12 in French.

A run that breaks the grammar of a number ends there: ``deux trois`` is two numbers, ``des
millions`` none (a scale word never starts a number, except ``mille`` and ``cent``). The module
says nothing of units: ``numbers.py`` decides which runs are read.

Standard library only: the plugin's hooks may import it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

_UNITS = {
    "zéro": 0,
    "zero": 0,
    "un": 1,
    "une": 1,
    "deux": 2,
    "trois": 3,
    "quatre": 4,
    "cinq": 5,
    "six": 6,
    "sept": 7,
    "huit": 8,
    "neuf": 9,
    "dix": 10,
    "onze": 11,
    "douze": 12,
    "treize": 13,
    "quatorze": 14,
    "quinze": 15,
    "seize": 16,
    "vingt": 20,
    "vingts": 20,
    "trente": 30,
    "quarante": 40,
    "cinquante": 50,
    "soixante": 60,
    "septante": 70,
    "huitante": 80,
    "octante": 80,
    "nonante": 90,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}
_DIGITS = {  # after « point »: digit by digit
    word: n
    for n, word in enumerate(("zero", "one", "two", "three", "four", "five", "six", "seven"))
} | {"eight": 8, "nine": 9}
_HUNDREDS = frozenset({"cent", "cents", "hundred", "hundreds"})
_SCALES: dict[str, tuple[Decimal, ...]] = {
    "mille": (Decimal(10) ** 3,),
    "thousand": (Decimal(10) ** 3,),
    "thousands": (Decimal(10) ** 3,),
    "million": (Decimal(10) ** 6,),
    "millions": (Decimal(10) ** 6,),
    "milliard": (Decimal(10) ** 9,),
    "milliards": (Decimal(10) ** 9,),
    "billion": (Decimal(10) ** 9, Decimal(10) ** 12),  # English, French
    "billions": (Decimal(10) ** 9, Decimal(10) ** 12),
}
_NOT_FIRST = frozenset(_SCALES) - {"mille"} | {"cents", "hundreds"}  # « des millions »
_LINKS = {"et": frozenset({"un", "une", "onze"}), "and": frozenset()}  # vingt et un; hundred and
_DECIMAL_POINTS = frozenset({"virgule", "point"})
_TOKEN = re.compile(r"[^\W\d_]+")
_GAP = re.compile("[ \t\u00a0\u202f\u2011-]+")  # what may stand between two number words
MAX_VALUE = Decimal(10) ** 15


@dataclass(frozen=True)
class WordNumber:
    """A run of number words: ``text[start:end]``, its readings and what it carries."""

    start: int
    end: int
    readings: tuple[tuple[Decimal, Decimal], ...]  # (value, tolerance): two for « billion »
    large: bool  # a scale of a million or more: « trois millions »
    decimal: bool  # « deux virgule cinq »
    single: bool  # one word: « un », « mille »


@dataclass
class _Parse:
    big: tuple[Decimal, ...] = (Decimal(0),)  # millions and more, one per reading of billion
    small: int = 0  # thousands
    current: int = 0  # below a thousand
    last_scale: tuple[Decimal, ...] = ()  # the multiplier of the last word, when a scale
    large: bool = False
    words: int = 0


def _tokens(text: str) -> list[tuple[str, int, int]]:
    return [(m.group(0).casefold(), m.start(), m.end()) for m in _TOKEN.finditer(text)]


def _joined(text: str, left: tuple[str, int, int], right: tuple[str, int, int]) -> bool:
    gap = text[left[2] : right[1]]
    return _GAP.fullmatch(gap) is not None


def _add_unit(state: _Parse, value: int, previous: str | None) -> bool:
    rest = state.current % 100
    if previous == "quatre" and value == 20 and rest == 4:  # quatre-vingt(s)
        state.current += 76
        return True
    if rest == 0:
        state.current += value
        return True
    tens = rest % 10 == 0 and rest >= 20
    if tens and 1 <= value <= 9:
        state.current += value
        return True
    if rest in (60, 80) and 10 <= value <= 19:  # soixante-dix, quatre-vingt-onze
        state.current += value
        return True
    if rest == 10 and 7 <= value <= 9 and previous == "dix":  # dix-sept
        state.current += value
        return True
    return False


def _add_hundred(state: _Parse) -> bool:
    if state.current >= 10:
        return False
    state.current = (state.current or 1) * 100
    return True


def _add_scale(state: _Parse, word: str) -> bool:
    multipliers = _SCALES[word]
    if multipliers[0] == 1000:
        if state.small or state.current >= 1000:
            return False
        state.small = (state.current or 1) * 1000
        state.current = 0
    else:
        count = state.small + state.current or 1
        if len(multipliers) > len(state.big):
            state.big = tuple(state.big[0] for _ in multipliers)
        elif len(state.big) > len(multipliers):
            multipliers = tuple(multipliers[0] for _ in state.big)
        state.big = tuple(b + count * m for b, m in zip(state.big, multipliers, strict=True))
        state.small = state.current = 0
        state.large = True
    state.last_scale = multipliers
    return True


def _integer(tokens: list[tuple[str, int, int]], text: str, i: int) -> tuple[_Parse, int]:
    """The longest integer from ``tokens[i]``, and the index after it."""
    state = _Parse()
    previous: str | None = None
    n = i
    while n < len(tokens):
        word = tokens[n][0]
        if n > i and not _joined(text, tokens[n - 1], tokens[n]):
            break
        if word in _LINKS:
            follows = n + 1 < len(tokens) and _joined(text, tokens[n], tokens[n + 1])
            nxt = tokens[n + 1][0] if follows else ""
            rest = state.current % 100
            french = word == "et" and nxt in _LINKS["et"] and rest in (20, 30, 40, 50, 60)
            english = word == "and" and rest == 0 and state.current and nxt in _UNITS
            if not (french or english) or n == i:
                break
            previous, n = word, n + 1
            continue
        if n == i and word in _NOT_FIRST:
            break
        if word in _UNITS:
            ok = _add_unit(state, _UNITS[word], previous)
            last_scale: tuple[Decimal, ...] = ()
        elif word in _HUNDREDS:
            ok = _add_hundred(state)
            last_scale = ()
        elif word in _SCALES:
            ok = _add_scale(state, word)
            last_scale = state.last_scale
        else:
            break
        if not ok:
            break
        state.last_scale = last_scale
        state.words += 1
        previous, n = word, n + 1
    if previous in _LINKS:  # « vingt et » alone: the link is not part of the number
        n -= 1
    return state, n


def _fraction(tokens: list[tuple[str, int, int]], text: str, i: int) -> tuple[str, int]:
    """The decimals after ``virgule`` (a French number) or ``point`` (English digits)."""
    if i >= len(tokens) or not _joined(text, tokens[i - 1], tokens[i]):
        return "", i
    if tokens[i - 1][0] == "point":
        digits = ""
        n = i
        while n < len(tokens) and tokens[n][0] in _DIGITS:
            if n > i and not _joined(text, tokens[n - 1], tokens[n]):
                break
            digits += str(_DIGITS[tokens[n][0]])
            n += 1
        return digits, n
    zeros = ""
    n = i
    while n < len(tokens) and tokens[n][0] in ("zéro", "zero"):
        if n > i and not _joined(text, tokens[n - 1], tokens[n]):
            break
        zeros += "0"
        n += 1
    if n < len(tokens) and (n == i or _joined(text, tokens[n - 1], tokens[n])):
        stop = next((k for k in range(n, len(tokens)) if tokens[k][0] in _SCALES), len(tokens))
        state, end = _integer(tokens[:stop], text, n)  # « virgule cinq millions »: the scale after
        if state.words:
            return zeros + str(state.current), end
    return zeros, n


def _number(tokens: list[tuple[str, int, int]], text: str, i: int) -> tuple[WordNumber, int] | None:
    state, n = _integer(tokens, text, i)
    if not state.words:
        return None
    decimals = ""
    scales: tuple[Decimal, ...] = (Decimal(1),)  # « deux virgule cinq millions »
    if (
        n < len(tokens)
        and tokens[n][0] in _DECIMAL_POINTS
        and _joined(text, tokens[n - 1], tokens[n])
        and not state.small
        and not state.large
    ):
        decimals, after = _fraction(tokens, text, n + 1)
        if decimals:
            n = after
            scale = tokens[n][0] if n < len(tokens) else ""
            if scale in _SCALES and _joined(text, tokens[n - 1], tokens[n]):
                scales, state.last_scale, n = _SCALES[scale], _SCALES[scale], n + 1
                state.large = scales[0] >= 10**6
    readings: list[tuple[Decimal, Decimal]] = []
    half = Decimal("0.5").scaleb(-len(decimals))
    for big in state.big:
        whole = big + state.small + state.current
        value = Decimal(f"{whole}.{decimals}") if decimals else whole
        readings += [(value * scale, half * scale) for scale in scales]
    if state.last_scale and not decimals:  # « trois millions »: rounded to the scale
        repeat = len(readings) // len(state.last_scale)
        readings = [
            (value, Decimal("0.5") * scale)
            for (value, _), scale in zip(readings, state.last_scale * repeat, strict=True)
        ]
    if any(value >= MAX_VALUE for value, _ in readings):
        return None
    found = WordNumber(
        start=tokens[i][1],
        end=tokens[n - 1][2],
        readings=tuple(dict.fromkeys(readings)),
        large=state.large,
        decimal=bool(decimals),
        single=state.words == 1 and not decimals,
    )
    return found, n


def word_numbers(text: str) -> list[WordNumber]:
    """Every run of number words of ``text``, in order, without overlap."""
    tokens = _tokens(text)
    found: list[WordNumber] = []
    i = 0
    while i < len(tokens):
        parsed = _number(tokens, text, i)
        if parsed is None:
            i += 1
            continue
        number, i = parsed
        found.append(number)
    return found


__all__ = ["WordNumber", "word_numbers"]
