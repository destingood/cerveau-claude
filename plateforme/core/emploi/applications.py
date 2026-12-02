"""The rules of an application's life, without a model (ADR-081): its statuses, the changes they
allow, the reminder due and how long it is kept.

- An application answers one offer kept by ``offres``; it starts as ``brouillon``. The user
  records that it was sent (``envoyee``) and on which day: no date is ever invented (R1, R12),
  and a day after today, in Europe/Paris, is refused.
- Days follow each other: a status never comes before the sending day nor before the current
  status's day (« relance_2 » before « relance_1 », « refus » before « entretien »), and a
  sending day older than the retention period is refused (a mistyped year: such an application
  would already be deleted). The bound is the retention, not the day the offer was read: the
  user may record an application sent before he gave CERVEAU its offer (review of PR3).
- Reminders are proposals, never sent: the first ``premiere_jours`` days after the sending day,
  the second ``seconde_jours`` days after it (``config/emploi.yaml``, « J+7 puis J+14 »). Once
  the second is recorded, the application is to be filed « sans réponse ». A status changes only
  when the user records it.
- Offers and applications are deleted ``mois`` months after their last event (« 12 mois »): a
  day ``mois`` months before today, the same day of the month (the month's last day when it has
  no such day), keeps what happened on it and deletes what happened before.

Errors name a status or a field, never a value the user wrote.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal, get_args
from zoneinfo import ZoneInfo

from core.verification.dates import TIMEZONE

Status = Literal[
    "brouillon",
    "envoyee",
    "relance_1",
    "relance_2",
    "entretien",
    "refus",
    "offre",
    "sans_reponse",
    "abandon",
]
STATUSES: tuple[Status, ...] = get_args(Status)
# What ``statut`` records: ``brouillon`` is the start, ``envoyee`` has its own mode.
Recorded = Literal[
    "relance_1", "relance_2", "entretien", "refus", "offre", "sans_reponse", "abandon"
]
Action = Literal["relance_1", "relance_2", "sans_reponse"]
_ANSWERS: frozenset[Status] = frozenset({"entretien", "refus", "offre", "abandon"})
TRANSITIONS: dict[Status, frozenset[Status]] = {
    "brouillon": frozenset({"envoyee", "abandon"}),
    "envoyee": frozenset({"relance_1", "sans_reponse"}) | _ANSWERS,
    "relance_1": frozenset({"relance_2", "sans_reponse"}) | _ANSWERS,
    "relance_2": frozenset({"sans_reponse"}) | _ANSWERS,
    "entretien": frozenset({"refus", "offre", "abandon"}),
    "sans_reponse": _ANSWERS,  # a late answer
    "refus": frozenset(),
    "offre": frozenset(),
    "abandon": frozenset(),
}
NEXT: dict[Status, Action] = {
    "envoyee": "relance_1",
    "relance_1": "relance_2",
    "relance_2": "sans_reponse",
}


class ApplicationError(Exception):
    """A change the rules refuse; the message names statuses and fields, never a value."""


@dataclass(frozen=True)
class Step:
    """What the rules propose next for a sent application, and from which day."""

    action: Action
    due: date


def paris_today(now: datetime) -> date:
    """The day of ``now`` in Europe/Paris: the day the user lives (ADR-081)."""
    return now.astimezone(ZoneInfo(TIMEZONE)).date()


def user_date(raw: str, today: date, field: str = "date") -> date:
    """A day the user gave, ``AAAA-MM-JJ``; none after ``today``."""
    try:
        day = date.fromisoformat(raw)
    except ValueError:
        raise ApplicationError(f"{field} invalide : attendu AAAA-MM-JJ") from None
    if len(raw) != 10:
        raise ApplicationError(f"{field} invalide : attendu AAAA-MM-JJ")
    if day > today:
        raise ApplicationError(f"{field} dans le futur (Europe/Paris) : refusée")
    return day


def check_change(current: Status, wanted: Status) -> None:
    if wanted not in TRANSITIONS[current]:
        raise ApplicationError(f"statut {wanted} impossible depuis {current}")


def check_after_sending(day: date, sent_on: date | None) -> None:
    """A reminder or an answer cannot come before the sending day."""
    if sent_on is not None and day < sent_on:
        raise ApplicationError("date antérieure à l'envoi : refusée")


def check_after_status(day: date, status: Status, status_on: date | None) -> None:
    """A new status cannot come before the current one's day."""
    if status_on is not None and day < status_on:
        raise ApplicationError(f"date antérieure au statut actuel ({status}) : refusée")


def check_sending_day(day: date, today: date, months: int) -> None:
    """A sending day before the retention's cutoff is refused: the application would be gone."""
    if expired(day, today, months):
        raise ApplicationError(
            f"date d'envoi antérieure à la durée de conservation ({months} mois) : refusée"
        )


def next_step(status: Status, sent_on: date | None, first: int, second: int) -> Step | None:
    """The next proposal of a sent application: the first reminder ``first`` days after the
    sending day, the second ``second`` days after it, then « sans réponse »; ``None`` for any
    other status."""
    action = NEXT.get(status)
    if action is None or sent_on is None:
        return None
    delay = first if action == "relance_1" else second
    return Step(action=action, due=sent_on + timedelta(days=delay))


def months_before(day: date, months: int) -> date:
    """``day`` ``months`` months earlier, on the same day of the month or the month's last."""
    index = day.year * 12 + day.month - 1 - months
    year, month = divmod(index, 12)
    month += 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def expired(last_event: date, today: date, months: int) -> bool:
    """Kept on the day ``months`` months before ``today``, deleted before it."""
    return last_event < months_before(today, months)


def application_id(offer_id: str) -> str:
    """One application per offer: its identifier follows the offer's."""
    return "cand-" + offer_id.removeprefix("off-")


__all__ = [
    "NEXT",
    "STATUSES",
    "TRANSITIONS",
    "Action",
    "ApplicationError",
    "Recorded",
    "Status",
    "Step",
    "application_id",
    "check_after_sending",
    "check_after_status",
    "check_change",
    "check_sending_day",
    "expired",
    "months_before",
    "next_step",
    "paris_today",
    "user_date",
]
