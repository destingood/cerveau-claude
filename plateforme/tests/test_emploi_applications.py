"""The rules of an application's life (ADR-081): statuses, reminders at J+7 then J+14, the day
in Europe/Paris and the retention of « 12 mois »."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st

from core.emploi.applications import (
    STATUSES,
    TRANSITIONS,
    ApplicationError,
    Step,
    application_id,
    check_after_sending,
    check_after_status,
    check_change,
    check_sending_day,
    expired,
    months_before,
    next_step,
    paris_today,
    user_date,
)

TODAY = date(2026, 12, 2)


def test_the_day_is_the_one_of_paris() -> None:
    late = datetime(2026, 12, 1, 23, 30, tzinfo=UTC)  # 00:30 on the 2nd in Paris
    assert paris_today(late) == date(2026, 12, 2)
    assert paris_today(datetime(2026, 7, 1, 21, 59, tzinfo=UTC)) == date(2026, 7, 1)
    assert paris_today(datetime(2026, 7, 1, 22, 0, tzinfo=UTC)) == date(2026, 7, 2)


def test_a_day_the_user_gives_is_read_and_never_in_the_future() -> None:
    assert user_date("2026-11-20", TODAY) == date(2026, 11, 20)
    assert user_date("2026-12-02", TODAY) == TODAY
    with pytest.raises(ApplicationError, match=r"date dans le futur \(Europe/Paris\)"):
        user_date("2026-12-03", TODAY)
    for raw in ("20/11/2026", "2026-11-31", "hier", "20261120", ""):
        with pytest.raises(ApplicationError, match="date invalide : attendu AAAA-MM-JJ"):
            user_date(raw, TODAY)
    with pytest.raises(ApplicationError, match=r"^envoi invalide"):
        user_date("x", TODAY, "envoi")


def test_each_status_has_its_changes_and_none_reaches_back_to_a_draft() -> None:
    assert set(TRANSITIONS) == set(STATUSES)
    assert all("brouillon" not in allowed for allowed in TRANSITIONS.values())
    assert TRANSITIONS["brouillon"] == {"envoyee", "abandon"}
    assert not TRANSITIONS["refus"] and not TRANSITIONS["offre"] and not TRANSITIONS["abandon"]
    check_change("envoyee", "relance_1")
    check_change("relance_1", "relance_2")
    check_change("relance_2", "sans_reponse")
    check_change("sans_reponse", "entretien")  # a late answer
    for current, wanted in [
        ("brouillon", "relance_1"),
        ("envoyee", "relance_2"),
        ("envoyee", "envoyee"),
        ("refus", "entretien"),
        ("entretien", "relance_1"),
    ]:
        with pytest.raises(ApplicationError, match=f"statut {wanted} impossible depuis {current}"):
            check_change(current, wanted)  # type: ignore[arg-type]


def test_nothing_happens_before_the_sending_day() -> None:
    check_after_sending(date(2026, 11, 20), date(2026, 11, 20))
    check_after_sending(date(2026, 11, 20), None)
    with pytest.raises(ApplicationError, match="date antérieure à l'envoi"):
        check_after_sending(date(2026, 11, 19), date(2026, 11, 20))


def test_a_status_never_comes_before_the_current_one() -> None:
    """Review of PR3: « relance_2 » before « relance_1 », « refus » before « entretien »."""
    check_after_status(date(2026, 11, 27), "relance_1", date(2026, 11, 27))  # the same day
    check_after_status(date(2026, 11, 20), "brouillon", None)
    for status in ("relance_1", "entretien"):
        with pytest.raises(
            ApplicationError, match=rf"^date antérieure au statut actuel \({status}\) : refusée$"
        ):
            check_after_status(date(2026, 11, 26), status, date(2026, 11, 27))  # type: ignore[arg-type]


def test_a_sending_day_is_never_older_than_the_retention() -> None:
    """Review of PR3: the day twelve months back is the oldest sending day; before it, the
    application would already be deleted (a mistyped year)."""
    check_sending_day(date(2025, 12, 2), TODAY, 12)
    with pytest.raises(
        ApplicationError, match=r"^date d'envoi antérieure à la durée de conservation \(12 mois\)"
    ):
        check_sending_day(date(2025, 12, 1), TODAY, 12)
    check_sending_day(date(2026, 6, 2), TODAY, 6)
    with pytest.raises(ApplicationError, match=r"\(6 mois\)"):
        check_sending_day(date(2026, 6, 1), TODAY, 6)


def test_reminders_come_at_j7_then_j14_then_sans_reponse() -> None:
    sent = date(2026, 11, 10)
    assert next_step("envoyee", sent, 7, 14) == Step("relance_1", date(2026, 11, 17))
    assert next_step("relance_1", sent, 7, 14) == Step("relance_2", date(2026, 11, 24))
    assert next_step("relance_2", sent, 7, 14) == Step("sans_reponse", date(2026, 11, 24))
    assert next_step("relance_1", sent, 3, 10) == Step("relance_2", date(2026, 11, 20))
    for status in ("brouillon", "entretien", "refus", "offre", "sans_reponse", "abandon"):
        assert next_step(status, sent, 7, 14) is None  # type: ignore[arg-type]
    assert next_step("envoyee", None, 7, 14) is None


def test_retention_keeps_the_day_twelve_months_back_and_deletes_before_it() -> None:
    assert months_before(TODAY, 12) == date(2025, 12, 2)
    assert months_before(date(2026, 3, 31), 1) == date(2026, 2, 28)
    assert months_before(date(2028, 3, 31), 1) == date(2028, 2, 29)
    assert months_before(date(2026, 1, 15), 1) == date(2025, 12, 15)
    assert months_before(date(2026, 1, 15), 25) == date(2023, 12, 15)
    assert not expired(date(2025, 12, 2), TODAY, 12)
    assert expired(date(2025, 12, 1), TODAY, 12)
    assert not expired(TODAY, TODAY, 1)


@given(st.dates(min_value=date(2001, 1, 1), max_value=date(2099, 12, 31)), st.integers(1, 120))
def test_months_before_is_always_earlier_and_never_more_than_a_month_off(
    day: date, months: int
) -> None:
    back = months_before(day, months)
    assert back < day
    assert (day.year - back.year) * 12 + day.month - back.month == months


def test_one_application_per_offer() -> None:
    assert application_id("off-d2cfbbe5cd62df0a") == "cand-d2cfbbe5cd62df0a"
