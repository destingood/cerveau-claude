"""Where each number and date of a draft comes from: the R1 trace (plan of phase 2, B33, B35).

The evidence of a request, in order of priority:

1. the figures of each tool output, by value then by display (``performance_report#1 ›
   mesures/twr``): a figure knows its unit and its sign (``numbers.py``);
2. the other texts of each tool output (string leaves, keys that hold a digit, numbers outside a
   figure), cited by the call alone (``finance_data#2``);
3. the texts the request gathered: the question, the date of the day, the pages read
   (``source [n]``) and the search results.

``trace`` lists the numbers and dates of a draft, in order, each with the first evidence that
supports it, or none. A number that a source matches with the contrary sign is *contrary*: it is
not traced. The audit keeps the table without the numbers themselves (R11), so the share of
traced numbers is measured on every request.

Two options of ``trace`` (B1.1), used by the MCP bridge:

- ``metrics``: a number given as a computed metric (VaR, volatilité, Sharpe…, ``metrics.py``) is
  supported by a tool figure of that metric only, never by a text, a page or a search result;
- ``said``: the user's own figures, as their messages gave them (``user_said.py``, B360): the
  journaled keyed digests of a session's messages for the bridge, never words the caller copies.
  A number or a date that no evidence supports is traced to them (origin ``utilisateur``) when it
  is one of their numbers (the same value, rounding, percent and currency: ``25 000 €`` for
  ``vingt-cinq mille euros``, not ``25 k€``) with a sign that agrees, or one of their dates. They
  never support a metric, nor a number that a source contradicts, and their rows stay apart
  (``Traced.user``): the user may be wrong, and the answer says whose figure it is.

A number of a group of digits split by a line break or a tab (``12\n500``, B360) is refused,
whatever the evidence: read either way, it could show another value than the one checked.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from core.verification.dates import DateKey, DateMention, derived, duration_keys, extract_dates
from core.verification.figures import FIGURE_KEYS, Figure
from core.verification.metrics import figure_metric
from core.verification.numbers import (
    Sign,
    Support,
    extract_numbers,
    masked,
    split_groups,
    supporting,
    text_supports,
)
from core.verification.user_said import USER_ORIGIN, UserSaid

TraceKind = Literal["nombre", "date", "mois", "jour", "heure", "duree"]
FIGURE_ORIGIN = " › "  # call › figure id
MAGNITUDE_METRICS = frozenset({"var", "cvar", "drawdown"})  # a loss a tool may give unsigned
_COST_ID = re.compile(  # a figure id that names a loss or a cost (B92)
    r"(?<![a-z])(?:frais|fees?|co[uû]ts?|costs?|commissions?|charges?|pertes?|loss(?:es)?"
    r"|d[ée]penses?|imp[oô]ts?|tax(?:es)?)(?![a-z])"
)
CallId = Annotated[str, Field(min_length=1, max_length=120)]


class ToolOutput(BaseModel):
    """What one tool call returned, as the check reads it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    call: CallId  # "<tool>#<n>": the n-th call of this tool in the request
    tool: str
    figures: tuple[Figure, ...] = ()
    texts: tuple[str, ...] = ()


def tool_output(call: str, tool: str, payload: object) -> ToolOutput:
    """Split a structured tool output into its figures and its other texts."""
    figures: list[Figure] = []
    texts: list[str] = []

    def walk(item: object) -> None:
        if isinstance(item, dict):
            if item.keys() == FIGURE_KEYS:
                figures.append(Figure.model_validate(item))
                return
            for key, value in item.items():
                if any(ch.isdigit() for ch in str(key)):
                    texts.append(str(key))
                walk(value)
        elif isinstance(item, list | tuple):
            for value in item:
                walk(value)
        elif isinstance(item, str):
            texts.append(item)
        elif isinstance(item, int | float) and not isinstance(item, bool):
            texts.append(repr(item))  # a loose number: no display, cited as written

    walk(payload)
    return ToolOutput(call=call, tool=tool, figures=tuple(figures), texts=tuple(texts))


def _currencies(unit: str) -> frozenset[str]:
    if unit.endswith("/EUR"):  # a rate: units of XXX for one euro
        return frozenset({unit.removesuffix("/EUR")})
    is_code = len(unit) == 3 and unit.isalpha() and unit.isupper()  # EUR, USD
    return frozenset({unit}) if is_code else frozenset()


def _figure_sign(figure: Figure) -> Sign | None:
    """The sign the display shows: a value that rounds to zero has none."""
    shown = extract_numbers(figure.display)
    if shown and shown[0].sign == "-" and shown[0].explicit:
        return "-"
    if shown and all(r.value == 0 for r in shown[0].readings):
        return None
    return "+" if figure.value > 0 else "-" if figure.value < 0 else None


def figure_supports(figure: Figure, origin: str) -> list[Support]:
    """The value of a figure (a fraction for ``%``), then each number of its display."""
    sign = _figure_sign(figure)
    percent = figure.unit == "%"
    value = abs(Decimal(repr(figure.value)))
    metric = figure_metric(figure.id)
    magnitude = metric in MAGNITUDE_METRICS or _COST_ID.search(figure.id.casefold()) is not None
    supports = [
        Support(
            frozenset({value}),
            origin,
            percent,
            _currencies(figure.unit),
            sign,
            exact=True,
            metric=metric,
            magnitude=magnitude,
        )
    ]
    for shown in extract_numbers(figure.display):
        french = shown.readings[: 2 if shown.percent else 1]  # 1,175 is never 1175 here
        values = frozenset(r.value for r in french if r.fraction is shown.percent)
        currencies = frozenset({shown.currency}) if shown.currency else frozenset()
        supports.append(
            Support(
                values,
                origin,
                shown.percent,
                currencies,
                sign,
                exact=True,
                metric=metric,
                magnitude=magnitude,
            )
        )
    return supports


@dataclass(frozen=True)
class Traced:
    kind: TraceKind
    text: str
    start: int
    end: int
    origin: str | None  # the supporting evidence, or the contrary one
    contrary: bool = False  # a source matches the value with the contrary sign
    user: bool = False  # supported by the user's words only (USER_ORIGIN)

    @property
    def traced(self) -> bool:
        return self.origin is not None and not self.contrary


class Evidence:
    """The numbers and dates a request may cite, each with its origin."""

    def __init__(
        self, texts: Iterable[tuple[str, str]] = (), outputs: Iterable[ToolOutput] = ()
    ) -> None:
        self.supports: list[Support] = []
        self.dates: dict[DateKey, tuple[int, str]] = {}  # rank of the first origin, origin
        sourced: list[tuple[str, str]] = []
        for output in outputs:
            for figure in output.figures:
                self.supports += figure_supports(figure, f"{output.call}{FIGURE_ORIGIN}{figure.id}")
            sourced += [(output.call, text) for text in output.texts]
        for rank, (origin, text) in enumerate([*sourced, *texts]):
            self.supports += text_supports(text, origin)
            plain = masked(text)
            keys = {key for d in extract_dates(plain, lenient=True) for key in d.keys}
            for key in derived(keys | duration_keys(plain)):
                self.dates.setdefault(key, (rank, origin))


def _readings(found: DateMention) -> list[tuple[TraceKind, frozenset[DateKey]]]:
    """A draft date or time, then its other readings (B93: in Paris, a clock time)."""
    return [(found.kind, found.keys), *found.alternatives]


def _date_origin(found: DateMention, evidence: Evidence) -> tuple[TraceKind, str | None]:
    """The first reading whose keys all have an origin, with the first of these origins."""
    for kind, keys in _readings(found):
        known = [evidence.dates.get(key) for key in keys]
        if keys and all(known):
            return kind, min(o for o in known if o is not None)[1]
    return found.kind, None


def trace(
    draft: str, evidence: Evidence, *, metrics: bool = False, said: UserSaid | None = None
) -> list[Traced]:
    """The numbers and dates of ``draft``, in order, each with its origin or none; ``metrics``
    and ``said``: see the module docstring."""
    rows: list[Traced] = []
    splits = split_groups(draft)
    for mention in extract_numbers(draft):
        if any(start < mention.end and mention.start < end for start, end in splits):
            # B360: « 12\n500 » is neither 12 500 nor 12 and 500: refused
            rows.append(Traced("nombre", mention.text, mention.start, mention.end, None))
            continue
        support, contrary = supporting(mention, evidence.supports, metrics=metrics)
        origin = support.origin if support is not None else None
        if origin is None and said is not None and said.number(mention):
            rows.append(
                Traced("nombre", mention.text, mention.start, mention.end, USER_ORIGIN, user=True)
            )
            continue
        rows.append(Traced("nombre", mention.text, mention.start, mention.end, origin, contrary))
    for found in extract_dates(masked(draft)):
        kind, origin = _date_origin(found, evidence)
        if origin is None and said is not None:
            readings = [k for k, keys in _readings(found) if keys and said.date(keys)]
            if readings:
                rows.append(
                    Traced(readings[0], found.text, found.start, found.end, USER_ORIGIN, user=True)
                )
                continue
        rows.append(Traced(kind, found.text, found.start, found.end, origin))
    return sorted(rows, key=lambda row: row.start)


__all__ = [
    "FIGURE_ORIGIN",
    "USER_ORIGIN",
    "Evidence",
    "ToolOutput",
    "TraceKind",
    "Traced",
    "figure_supports",
    "tool_output",
    "trace",
]
