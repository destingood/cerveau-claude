"""Every date and time of a draft must come from a tool output, the question or a source (R1, B33).

Read in French and English notations: ``18/10/2026``, ``2026-10-18``, ``2026-10-18T13:00:00Z``,
``18 octobre 2026``, ``1er janvier 2025``, ``le premier mars 2026``, ``October 18, 2026``, a month
(``octobre 2026``), a day without its year (``le 18 octobre``, ``le vingt et un mars``), a time
(``13:00``, ``13 h 30``, ``13 h``) and a duration (``pendant 2 h``).

- A full date matches the same day in a source, whatever the notation. A numeric date of a source
  that reads both ways (``03/04/2025``, an English page may mean 4 March) gives both readings; a
  draft, written in French, reads the day first.
- A day may be written in words before its month (B93: ``premier``, ``deux`` … ``trente et
  un``), with a year in digits or in words (``le premier mars deux mille vingt-six``).
- A month matches any date of that month in a source, a day without year any date of that day.
- A time matches the same hour and minute in a source, as written, or (B93) the time in
  ``Europe/Paris`` of a source time written with its offset (``2026-11-25T18:00:00Z`` supports
  ``19 h`` in winter); without the time zone database, nothing is converted. A draft time
  labelled ``UTC``, ``GMT`` or ``Z`` matches only a source time labelled UTC as written
  (``18:00Z``, ``+00:00``, ``18 h UTC``): ``19 h UTC`` is refused against ``18:00Z``.
- A duration (B93, kind ``duree``, in minutes): ``N h`` or ``N h MM`` after ``pendant``,
  ``durant``, ``en``, ``sur``, ``dans``, ``il y a`` or ``toutes les`` (``pendant 2 h``). After
  ``de`` or ``pour``, or before ``de`` and a noun (``réunion de 2 h``, ``2 h de route``), it is
  a duration too, but the same clock time of a source also supports it (``le train de 8 h``).
  ``HH:MM`` and ``à 2 h`` stay clock times, and so does ``depuis 9 h``. A source duration is
  ``2 h``, ``2 heures`` or ``120 minutes``. Limit: up to 23 h 59 (``pendant 48 h`` is read as the
  number 48).
- A year alone is a number (``numbers.py``); the years of the source dates support it.
"""

from __future__ import annotations

import re
from collections.abc import Hashable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from functools import cache
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from core.verification.words import word_numbers

DateKind = Literal["date", "mois", "jour", "heure", "duree"]
DateKey = tuple[str, Hashable]  # a DateKind, or « heure_utc », « heure_paris » (B93)
TIMEZONE = "Europe/Paris"

_FULL_MONTHS = {
    "janvier": 1,
    "février": 2,
    "fevrier": 2,
    "mars": 3,
    "avril": 4,
    "mai": 5,
    "juin": 6,
    "juillet": 7,
    "août": 8,
    "aout": 8,
    "septembre": 9,
    "octobre": 10,
    "novembre": 11,
    "décembre": 12,
    "decembre": 12,
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}
_SHORT_MONTHS = {
    "janv": 1,
    "jan": 1,
    "févr": 2,
    "fevr": 2,
    "fév": 2,
    "fev": 2,
    "feb": 2,
    "mar": 3,
    "avr": 4,
    "apr": 4,
    "juil": 7,
    "jul": 7,
    "jun": 6,
    "aug": 8,
    "sept": 9,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "déc": 12,
    "dec": 12,
}
_MONTHS = {**_FULL_MONTHS, **_SHORT_MONTHS}
_UNITS = ("deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf")
_DAY_WORDS = {
    "premier": 1,
    **{word: n for n, word in enumerate(_UNITS, start=2)},
    **{"dix": 10, "onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15},
    **{"seize": 16, "dix sept": 17, "dix huit": 18, "dix neuf": 19, "vingt": 20},
    "vingt et un": 21,
    **{f"vingt {word}": n for n, word in enumerate(_UNITS, start=22)},
    "trente": 30,
    "trente et un": 31,
}
_SEPARATORS = re.compile(r"[\s‑-]+")


def _alternatives(names: dict[str, int]) -> str:
    return "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))


def _day_words() -> str:
    ordered = sorted(_DAY_WORDS, key=len, reverse=True)
    return "|".join(r"[\s‑-]+".join(map(re.escape, name.split())) for name in ordered)


_ANY_MONTH = rf"(?:{_alternatives(_MONTHS)})\.?"
_FULL_MONTH = rf"(?:{_alternatives(_FULL_MONTHS)})"
_UTC = r"(?:\s?(?:UTC|GMT|Z)(?![\w+\-−]))"
_DATES = re.compile(
    "|".join(
        [
            r"(?<![\d.,/-])(?P<iy>\d{4})-(?P<im>\d{2})-(?P<id>\d{2})"
            r"(?:[T ](?P<iH>\d{2}):(?P<iM>\d{2})(?::\d{2}(?:\.\d+)?)?(?P<iz>Z|[+-]\d{2}:?\d{2})?)?"
            r"(?!\d)",
            r"(?<![\d.,/:-])(?P<na>\d{1,2})(?P<sep>[/.-])(?P<nb>\d{1,2})(?P=sep)"
            r"(?P<ny>\d{4}|\d{2})(?!\d|[.,/-]\d)",
            rf"(?<![\w.,])(?P<wd>1er|\d{{1,2}})\s+(?P<wm>{_ANY_MONTH})\s+(?P<wy>\d{{4}})(?!\d)",
            rf"(?<![\w])(?P<em>{_ANY_MONTH})\s+(?P<ed>\d{{1,2}})(?:st|nd|rd|th)?,?\s+"
            r"(?P<ey>\d{4})(?!\d)",
            rf"(?<![\w])(?P<mm>{_FULL_MONTH})\s+(?P<my>\d{{4}})(?!\d)",
            rf"(?<![\w.,])(?P<jd>1er|\d{{1,2}})\s+(?P<jm>{_FULL_MONTH})(?![^\W\d_])",
            rf"(?<![\w])(?P<dw>{_day_words()})\s+(?P<dm>{_FULL_MONTH})(?![^\W\d_])"
            r"(?:\s+(?P<dy>\d{4})(?!\d))?",
            r"(?<![\d:,.])(?P<tH>\d{1,2})\s?(?P<tS>:|h)\s?(?P<tM>\d{2})(?![\d:]|[.,]\d)"
            rf"(?P<tU>{_UTC})?",
            rf"(?<![\d:,.])(?P<hH>\d{{1,2}})\s?h(?![^\W\d_])(?P<hU>{_UTC})?",
        ]
    ),
    re.IGNORECASE,
)
_CLOCK = re.compile(  # what keeps « N h » a clock time
    r"(?i)(?<![^\W\d_])(?:à|vers|dès|depuis|jusqu['’]?\s?à|avant|après|apres|at)\s*$"
)
_DURATION = re.compile(  # what makes « N h » a duration
    r"(?i)(?<![^\W\d_])(?:pendant|durant|en|sur|dans|il\s+y\s+a|toutes\s+les|tous\s+les)\s*$"
)
_DURATION_OR_CLOCK = re.compile(r"(?i)(?<![^\W\d_])(?:de|d['’]|pour)\s*$")
_THEN_NOUN = re.compile(r"\s*(?i:de\s+|d['’]\s*)[^\W\d_]")  # « 2 h de route »
_SOURCE_DURATIONS = re.compile(
    r"(?<![\d:,.])(?P<h>\d{1,3})\s?(?:heures?|hours?|hrs?)\b"
    r"(?:\s?(?:et\s)?(?P<m>\d{1,2})\s?(?:minutes?|mins?)\b)?"
    r"|(?<![\d:,.])(?P<n>\d{1,4})\s?(?:minutes?|mins?)\b",
    re.IGNORECASE,
)
_LOOK_BEHIND = 24  # characters read before a time for its cue
Reading = tuple[DateKind, frozenset[DateKey]]
_Found = tuple[DateKind, set[DateKey], tuple[Reading, ...]]  # kind, keys, other readings


@dataclass(frozen=True)
class DateMention:
    text: str
    start: int
    end: int
    kind: DateKind
    keys: frozenset[DateKey]  # a draft: all must be supported; a source: all are supports
    # a draft: other readings, each supported when all its keys are (B93: « 19 h » in Paris)
    alternatives: tuple[Reading, ...] = ()


def _month(name: str) -> int:
    return _MONTHS[name.rstrip(".").casefold()]


def _day(text: str) -> int:
    return 1 if text.casefold() == "1er" else int(text)


def _year(text: str) -> int:
    if len(text) == 4:
        return int(text)
    two = int(text)
    return 2000 + two if two < 70 else 1900 + two


def _date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _time(hour: str, minute: str = "0") -> tuple[int, int] | None:
    h, m = int(hour), int(minute)
    return (h, m) if h <= 23 and m <= 59 else None


@cache
def _paris() -> ZoneInfo | None:
    try:
        return ZoneInfo(TIMEZONE)
    except ZoneInfoNotFoundError:  # no tz database: nothing is converted
        return None


def _offset(zone: str) -> timedelta:
    if zone.upper() == "Z":
        return timedelta(0)
    digits = zone[1:].replace(":", "")
    size = timedelta(hours=int(digits[:2]), minutes=int(digits[2:]))
    return -size if zone[0] == "-" else size


def _converted(day: date, moment: tuple[int, int], zone: str) -> set[DateKey]:
    """B93: what a source time written with its offset also supports."""
    offset = _offset(zone)
    keys: set[DateKey] = {("heure_utc", moment)} if offset == timedelta(0) else set()
    paris = _paris()
    if paris is None:
        return keys
    at = datetime(day.year, day.month, day.day, *moment, tzinfo=timezone(offset))
    local = at.astimezone(paris)
    return keys | {("heure_paris", (local.hour, local.minute)), ("date", local.date())}


def _day_word(match: re.Match[str]) -> int:
    return _DAY_WORDS[" ".join(_SEPARATORS.split(match.group("dw").casefold()))]


def _word_year(text: str, end: int) -> tuple[int, int] | None:
    """A year in words right after ``text[:end]``: its value and where it ends."""
    rest = text[end : end + 60]
    found = word_numbers(rest)
    if not found or found[0].decimal or not rest[: found[0].start].isspace():
        return None
    value = found[0].readings[0][0]
    if len(found[0].readings) > 1 or not 1000 <= value <= 2999 or value != int(value):
        return None
    return int(value), end + found[0].end


def _cue(text: str, start: int, end: int) -> Literal["heure", "duree", "les deux"]:
    """B93: whether ``N h`` at ``text[start:end]`` is a clock time, a duration or either."""
    before = text[max(0, start - _LOOK_BEHIND) : start]
    if _CLOCK.search(before):
        return "heure"
    if _DURATION.search(before):
        return "duree"
    if _DURATION_OR_CLOCK.search(before) or _THEN_NOUN.match(text, end):
        return "les deux"
    return "heure"


def _clock(
    text: str, match: re.Match[str], hour: str, minute: str, *, lenient: bool
) -> _Found | None:
    """A time, or a duration (B93); the keys, then the other readings of a draft."""
    g = match.group
    moment = _time(hour, minute)
    if moment is None:
        return None
    if g("tU") or g("hU"):  # labelled UTC: as written only
        return (
            "heure",
            {("heure", moment), ("heure_utc", moment)} if lenient else {("heure_utc", moment)},
            (),
        )
    cue = "heure" if g("tS") == ":" else _cue(text, match.start(), match.end())
    clock: set[DateKey] = {("heure", moment)}
    minutes: set[DateKey] = {("duree", moment[0] * 60 + moment[1])}
    if lenient:  # a source: every reading it may give
        return "heure", clock | (minutes if cue != "heure" else set()), ()
    paris: Reading = ("heure", frozenset({("heure_paris", moment)}))
    if cue == "heure":
        return "heure", clock, (paris,)
    if cue == "duree":
        return "duree", minutes, ()
    return "duree", minutes, (("heure", frozenset(clock)), paris)


def _keys(text: str, match: re.Match[str], *, lenient: bool) -> _Found | None:
    g = match.group
    if g("iy"):
        day = _date(int(g("iy")), int(g("im")), int(g("id")))
        if day is None:
            return None
        keys: set[DateKey] = {("date", day)}
        if g("iH") and (moment := _time(g("iH"), g("iM"))) is not None:
            keys.add(("heure", moment))
            if g("iz") and lenient:
                keys |= _converted(day, moment, g("iz"))
        return "date", keys, ()
    if g("na"):
        a, b, year = int(g("na")), int(g("nb")), _year(g("ny"))
        readings = [_date(year, b, a)]
        if lenient:  # an English source writes the month first
            readings.append(_date(year, a, b))
        days: set[DateKey] = {("date", d) for d in readings if d is not None}
        return ("date", days, ()) if days else None
    if g("wd"):
        day = _date(int(g("wy")), _month(g("wm")), _day(g("wd")))
        return ("date", {("date", day)}, ()) if day else None
    if g("em"):
        day = _date(int(g("ey")), _month(g("em")), int(g("ed")))
        return ("date", {("date", day)}, ()) if day else None
    if g("mm"):
        return "mois", {("mois", (int(g("my")), _month(g("mm"))))}, ()
    if g("jd") or g("dw"):
        month = _month(g("jm") or g("dm"))
        day_of_month = _day(g("jd")) if g("jd") else _day_word(match)
        if g("dy"):
            day = _date(int(g("dy")), month, day_of_month)
            return ("date", {("date", day)}, ()) if day else None
        if _date(2024, month, day_of_month) is None:  # a leap year admits 29 February
            return None
        return "jour", {("jour", (month, day_of_month))}, ()
    if g("tH"):
        return _clock(text, match, g("tH"), g("tM"), lenient=lenient)
    return _clock(text, match, g("hH"), "0", lenient=lenient)


def extract_dates(text: str, *, lenient: bool = False) -> list[DateMention]:
    """The dates and times of ``text``; ``lenient`` for a source (both readings of 03/04/2025)."""
    mentions: list[DateMention] = []
    for match in _DATES.finditer(text):
        found = _keys(text, match, lenient=lenient)
        if found is None:
            continue
        kind, keys, alternatives = found
        start, end = match.span()
        if match.group("dw") and not match.group("dy") and kind == "jour":
            year = _word_year(text, end)  # « le premier mars deux mille vingt-six »
            day = (
                None
                if year is None
                else _date(year[0], _month(match.group("dm")), _day_word(match))
            )
            if year is not None and day is not None:
                kind, keys, end = "date", {("date", day)}, year[1]
        mentions.append(
            DateMention(text[start:end], start, end, kind, frozenset(keys), alternatives)
        )
    return mentions


def duration_keys(text: str) -> set[DateKey]:
    """B93: the durations a source writes in words of time (``2 heures``, ``120 minutes``); they
    stay numbers too, so they are no spans of ``date_spans``."""
    keys: set[DateKey] = set()
    for match in _SOURCE_DURATIONS.finditer(text):
        if match.group("n"):
            keys.add(("duree", int(match.group("n"))))
        elif (minutes := int(match.group("m") or 0)) <= 59:
            keys.add(("duree", int(match.group("h")) * 60 + minutes))
    return keys


def derived(keys: set[DateKey]) -> set[DateKey]:
    """What the dates of a source also support: their month and their day of the year."""
    more: set[DateKey] = set()
    for kind, value in keys:
        if kind == "date" and isinstance(value, date):
            more |= {("mois", (value.year, value.month)), ("jour", (value.month, value.day))}
    return keys | more


def date_spans(text: str) -> list[tuple[int, int]]:
    """Where the dates and times stand, for the number reader to skip them."""
    return [(m.start, m.end) for m in extract_dates(text, lenient=True)]


def years(keys: set[DateKey]) -> set[int]:
    return {value.year for kind, value in keys if kind == "date" and isinstance(value, date)} | {
        value[0] for kind, value in keys if kind == "mois" and isinstance(value, tuple)
    }


__all__ = [
    "TIMEZONE",
    "DateKey",
    "DateKind",
    "DateMention",
    "date_spans",
    "derived",
    "duration_keys",
    "extract_dates",
    "years",
]
