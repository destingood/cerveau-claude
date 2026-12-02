"""French typography of the CV and the letter (ADR-079): the spaces a French reader expects.

- a narrow no-break space (U+202F) before ``;``, ``:``, ``!`` and ``?``, and inside « »;
- a no-break space before ``%`` and ``€``, and between a month and its year;
- a date range « septembre 2021 – juin 2024 », which never breaks before the dash.

Web addresses and e-mail addresses are left untouched: a space inside one would break it. A ``:``
glued to the word before it (« 10:30 ») is left alone too; only a space before it is narrowed.
"""

from __future__ import annotations

import re

from core.emploi.profile import month_words

NNBSP = "\u202f"  # narrow no-break space
NBSP = "\u00a0"  # no-break space
_SPACES = "[ \u00a0\u202f]"
_URL = re.compile(
    r"(?:https?://|www\.)\S+|[^\s@\ue000\ue001]+@[^\s@\ue000\ue001]+\.[^\s@\ue000\ue001]+"
)
_BEFORE_STRONG = re.compile(rf"(?<=[^\s«]){_SPACES}*([;!?]+)")
_BEFORE_COLON = re.compile(rf"{_SPACES}+:")
_OPEN = re.compile(rf"«{_SPACES}*")
_CLOSE = re.compile(rf"{_SPACES}*»")
_HIDDEN = re.compile("\ue000([0-9]+)\ue001")
_UNIT = re.compile(rf"(?<=\d){_SPACES}*([%€])")


def _plain(text: str) -> str:
    text = _OPEN.sub("«" + NNBSP, text)
    text = _CLOSE.sub(NNBSP + "»", text)
    text = _BEFORE_STRONG.sub(lambda match: NNBSP + match.group(1), text)
    text = _BEFORE_COLON.sub(NNBSP + ":", text)
    return _UNIT.sub(lambda match: NBSP + match.group(1), text)


def french(text: str) -> str:
    """``text`` with French spaces, web and e-mail addresses left as they are."""
    kept: list[str] = []

    def hide(match: re.Match[str]) -> str:
        kept.append(match.group(0))
        return f"\ue000{len(kept) - 1}\ue001"  # private-use marks: no space, no sign

    shown = _plain(_URL.sub(hide, text))
    return _HIDDEN.sub(lambda match: kept[int(match.group(1))], shown)


def month(value: str) -> str:
    """« septembre 2021 », the month bound to its year."""
    return month_words(value).replace(" ", NBSP)


def period(start: str, end: str | None) -> str:
    """« septembre 2021 – juin 2024 » or « septembre 2021 – aujourd'hui »."""
    last = month(end) if end is not None else "aujourd'hui"
    return f"{month(start)}{NBSP}– {last}"


__all__ = ["NBSP", "NNBSP", "french", "month", "period"]
