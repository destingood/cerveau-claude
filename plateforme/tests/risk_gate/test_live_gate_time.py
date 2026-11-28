"""The live Risk Gate and time (B353, review of 28/11/2026): real time across a change of
offset, acceptances journaled after the decision, and an intent the broker already shows.

The clock may give its time in a zone that changes its offset (``ZoneInfo``): Python compares
and subtracts two datetimes of the same zone in wall time, so the gate works in UTC (m2).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest

from core.finance.model import PARIS
from core.risk_gate.live import LiveBook, evaluate_live, fingerprint
from tests.execution_cases import make_intent
from tests.risk_gate.test_live_gate import (
    LEVERAGE,
    LIMITS,
    NOW,
    accepted,
    book_data,
    config,
    failed,
    judge,
)

HOURLY = config(limits=LIMITS | {"max_orders_per_hour": 1, "max_orders_per_day": 10})


def world(now: datetime, *, book_age: timedelta = timedelta(minutes=1)) -> tuple[Any, LiveBook]:
    """An intent drafted two minutes before ``now``, citing a price three minutes old, and a
    book read ``book_age`` before ``now`` with a last price read with it; every instant is
    computed in UTC, real minutes, then given in UTC."""
    day, real = now.date(), now.astimezone(UTC)
    intent = make_intent(
        0,
        created_at=real - timedelta(minutes=2),
        decision_date=day,
        price_source__as_of=real - timedelta(minutes=3),
    )
    as_of = real - book_age
    facts = book_data()["instruments"]["FICT-ACME"] | {"priced_at": as_of}
    book = LiveBook.model_validate(
        book_data(
            as_of=as_of,
            day=day,
            instruments={"FICT-ACME": facts},
            orders_today=0,
            orders_last_hour=0,
        )
    )
    return intent, book


# Spring forward: 28/03/2027, 02:00 CET becomes 03:00 CEST ---------------------------------

SPRING = datetime(2027, 3, 28, 3, 30, tzinfo=PARIS)  # 01:30 UTC, 30 real minutes after


@pytest.mark.parametrize("minutes", [20, 50], ids=["across-the-change", "before-it"])
def test_the_rolling_hour_is_a_real_hour_in_spring(minutes: int) -> None:
    """m2: wall time puts 'an hour ago' at 02:30, a time that does not exist; an acceptance 20
    real minutes earlier fell out of the window."""
    intent, book = world(SPRING)
    sale = accepted(1, side="SELL", quantity=1, decided_at=SPRING - timedelta(minutes=minutes))
    real = sale.model_copy(
        update={"decided_at": SPRING.astimezone(UTC) - timedelta(minutes=minutes)}
    )
    got = evaluate_live(intent, HOURLY, book, now=SPRING, journaled=(real,))
    assert failed(got) == {"max_orders_per_hour": "trop d'ordres dans l'heure"}


def test_an_acceptance_more_than_a_real_hour_old_leaves_the_hour() -> None:
    intent, book = world(SPRING)
    old = accepted(
        1, side="SELL", quantity=1, decided_at=SPRING.astimezone(UTC) - timedelta(minutes=61)
    )
    assert evaluate_live(intent, HOURLY, book, now=SPRING, journaled=(old,)).result == "ACCEPTE"


# Fall back: 25/10/2026, 03:00 CEST becomes 02:00 CET --------------------------------------

AFTER = datetime(2026, 10, 25, 2, 15, fold=1, tzinfo=PARIS)  # 01:15 UTC, the second 02:15


def test_a_book_read_before_the_change_is_as_old_as_it_really_is() -> None:
    """m2: read at 02:10 CEST (00:10 UTC), judged at 02:15 CET (01:15 UTC): 65 real minutes,
    5 in wall time. Ten minutes allowed: refused."""
    before = datetime(2026, 10, 25, 2, 10, fold=0, tzinfo=PARIS)
    assert (AFTER - before) == timedelta(minutes=5)  # what wall time says
    intent, book = world(AFTER, book_age=timedelta(minutes=65))
    assert book.as_of == before.astimezone(UTC)
    shifted = LiveBook.model_validate(
        book.model_dump()
        | {
            "as_of": before,
            "instruments": {
                "FICT-ACME": book.instruments["FICT-ACME"].model_dump() | {"priced_at": before}
            },
        }
    )
    got = evaluate_live(intent, config(), shifted, now=AFTER)
    assert failed(got) == {"max_book_age_s": "trop ancien : livre, cours de FICT-ACME"}


def test_a_cited_price_read_before_the_change_is_as_old_as_it_really_is() -> None:
    cited = datetime(2026, 10, 25, 2, 10, fold=0, tzinfo=PARIS)  # 65 real minutes before
    intent, book = world(AFTER)
    intent = make_intent(
        0,
        created_at=AFTER.astimezone(UTC) - timedelta(minutes=2),
        decision_date=AFTER.date(),
        price_source__as_of=cited,
    )
    got = evaluate_live(intent, config(max_cited_price_age_s=600), book, now=AFTER)
    assert failed(got) == {"max_cited_price_age_s": "cours cité trop ancien"}


def test_the_rolling_hour_in_autumn_counts_what_a_real_hour_holds() -> None:
    intent, book = world(AFTER)
    inside = datetime(2026, 10, 25, 2, 20, fold=0, tzinfo=PARIS)  # 55 real minutes before
    sale = accepted(1, side="SELL", quantity=1, decided_at=inside)
    got = evaluate_live(intent, HOURLY, book, now=AFTER, journaled=(sale,))
    assert failed(got) == {"max_orders_per_hour": "trop d'ordres dans l'heure"}


# An acceptance journaled after the decision, whatever its day (m3) -------------------------


def test_an_acceptance_dated_the_next_day_still_counts() -> None:
    """A clock set back across midnight: the acceptance of 00:01 tomorrow spends its cash."""
    tomorrow = datetime(2026, 10, 18, 0, 1, tzinfo=PARIS)
    got = judge(
        book=book_data(cash_eur=Decimal("1500")), journaled=(accepted(1, decided_at=tomorrow),)
    )
    assert failed(got) == {"leverage": LEVERAGE}


def test_an_acceptance_of_the_day_before_does_not_count_today() -> None:
    yesterday = datetime(2026, 10, 16, 23, 59, tzinfo=PARIS)
    book = book_data(cash_eur=Decimal("1500"))
    assert judge(book=book, journaled=(accepted(1, decided_at=yesterday),)).result == "ACCEPTE"


# An intent the broker already shows (m4, the broker's own record) -------------------------


def test_an_intent_the_broker_already_shows_is_refused() -> None:
    book = book_data(known_intents=frozenset({fingerprint(make_intent(0))}))
    got = judge(book=book)
    assert failed(got) == {"idempotence": "déjà chez le courtier : jamais deux fois"}


def test_another_intent_known_to_the_broker_does_not_refuse() -> None:
    book = book_data(known_intents=frozenset({fingerprint(make_intent(1))}))
    assert judge(book=book).result == "ACCEPTE"


def test_the_decision_day_is_read_in_the_zone_whatever_the_clock_gives() -> None:
    """The same instant given in UTC or in Paris time: the same decision."""
    assert judge(now=NOW.astimezone(UTC)) == judge(now=NOW)
    assert NOW.astimezone(UTC).date() == date(2026, 10, 17)
