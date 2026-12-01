"""The live Risk Gate, the rest of B353: the broker's fees and the slippage in the order size,
the position and the cash (R10), the orders of a rolling hour, and the age of the last prices.

Each limit is met exactly, then crossed by the smallest unit; each new value of ``live.yaml``
refuses when it is absent, a marker, of the wrong type, not finite or out of its range.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest

from core.config.loader import LiveConfig, LiveTradingCosts, load_config
from core.finance.model import PARIS
from core.risk_gate.live import MASKED, NO_COSTS, JournaledOrder, fingerprint
from tests.execution_cases import make_intent
from tests.risk_gate.test_live_gate import (
    BAD_NUMBERS,
    LEVERAGE,
    LIMITS,
    LIVE,
    NO_FEES,
    NOW,
    ORDER,
    accepted,
    book_data,
    config,
    failed,
    judge,
    rate,
    raw,
)
from tests.test_execution_live import REPO

ROOMY = LIMITS | {"max_position_pct": 100}  # the order size alone, not the position
# The order: 10 x 123.45 EUR = 1 234.50 EUR, valued at its limit price (above the last, 120).
GROSS = Decimal("1234.50")
SOME_FEES = {
    "fixed_fee_eur": 1,
    "commission_pct": 0.1,  # 1.2345 EUR, under the minimum
    "min_commission_eur": 2,
    "slippage_bps": 10,  # 1.2345 EUR, rounded up to 1.24 (m6)
    "fx_conversion_bps": 50,  # an order in euros pays none
}
SOME_COST = GROSS + 1 + 2 + Decimal("1.24")  # 1 238.74 EUR
# An open order of 1 at 0.01 EUR with these fees: 1 + 2 + 0.01 (0.00001 rounded up).
OPEN_FEES = Decimal("3.01")


def fees(**changes: Any) -> dict[str, Any]:
    return NO_FEES | changes


def costly(fee_changes: dict[str, Any], **changes: Any) -> LiveConfig:
    return config(trading_costs=fees(**fee_changes), **changes)


# The shipped live.yaml -------------------------------------------------------------------


def test_the_shipped_live_file_refuses_on_every_new_value() -> None:
    got = judge(load_config(REPO / "config").live)
    reasons = failed(got)
    assert (
        reasons["max_cited_price_age_s"] == "max_cited_price_age_s absent de live.yaml (A_DEFINIR)"
    )
    assert reasons["max_orders_per_hour"] == "max_orders_per_hour absent de live.yaml (A_DEFINIR)"
    for name in ("max_order_pct", "max_position_pct", "leverage"):
        assert name in reasons


# trading_costs: every fee read, every bad value refused -----------------------------------

COSTED = ("max_order_pct", "max_position_pct", "leverage")  # the checks a fee enters


def test_without_trading_costs_every_costed_check_refuses() -> None:
    got = judge(raw(trading_costs=None))
    assert failed(got) == dict.fromkeys(COSTED, NO_COSTS)


def test_without_trading_costs_a_sale_is_refused_too() -> None:
    got = judge(raw(trading_costs=None), side="SELL")
    assert failed(got) == dict.fromkeys(("max_order_pct", "leverage"), NO_COSTS)


FEE_NAMES = tuple(LiveTradingCosts.model_fields)
BAD_FEES: list[tuple[Any, str]] = [
    (value, reason) for value, reason in BAD_NUMBERS if value not in (0,)
]


@pytest.mark.parametrize("name", FEE_NAMES)
@pytest.mark.parametrize(("value", "reason"), BAD_FEES)
def test_a_bad_fee_refuses(name: str, value: Any, reason: str) -> None:
    reason = reason.replace("une valeur > 0", "une valeur ≥ 0")
    got = judge(raw(trading_costs=fees(**{name: value})))
    assert failed(got) == dict.fromkeys(COSTED, f"trading_costs.{name}{reason}")


@pytest.mark.parametrize(
    ("name", "value", "reason"),
    [
        ("commission_pct", 100.01, "vaut 100.01 : au-delà de 100"),
        ("slippage_bps", 10_000.01, "vaut 10000.01 : au-delà de 10000"),
        ("fx_conversion_bps", 10_000.01, "vaut 10000.01 : au-delà de 10000"),
    ],
)
def test_a_rate_beyond_the_whole_refuses(name: str, value: float, reason: str) -> None:
    got = judge(raw(trading_costs=fees(**{name: value})))
    assert failed(got) == dict.fromkeys(COSTED, f"trading_costs.{name} {reason}")


def test_a_fee_absent_from_the_block_refuses() -> None:
    partial = LiveTradingCosts.model_construct(**(NO_FEES | {"slippage_bps": None}))
    got = judge(raw(trading_costs=partial))
    reason = "trading_costs.slippage_bps absent de live.yaml (A_DEFINIR)"
    assert failed(got) == dict.fromkeys(COSTED, reason)


@pytest.mark.parametrize("marker", ["A_DEFINIR", "A_VERIFIER"])
def test_the_loader_keeps_a_fee_marker_and_the_gate_refuses_it(marker: str) -> None:
    got = judge(config(trading_costs=fees(min_commission_eur=marker)))
    assert failed(got) == dict.fromkeys(
        COSTED, f"trading_costs.min_commission_eur vaut {marker} (R7)"
    )


def test_nil_fees_and_the_highest_rates_are_valid_values() -> None:
    assert judge().result == "ACCEPTE"
    top = fees(fx_conversion_bps=10_000)  # an order in euros pays no conversion
    assert judge(config(trading_costs=top)).result == "ACCEPTE"


# Each fee in the order size, met exactly then crossed by a cent of capital ----------------
# 2 % of the capital: the order's cost x 50 is the capital at the limit.


@pytest.mark.parametrize(
    ("fee_changes", "cost"),
    [
        ({"fixed_fee_eur": 5}, GROSS + 5),
        ({"commission_pct": 1}, GROSS + Decimal("12.35")),  # 12.345 rounded up
        ({"commission_pct": 1, "min_commission_eur": 20}, GROSS + 20),
        ({"slippage_bps": 100}, GROSS + Decimal("12.35")),
        ({"fixed_fee_eur": 0.001}, GROSS + Decimal("0.01")),  # a fraction of a cent: a cent
        (SOME_FEES, SOME_COST),
    ],
    ids=["fixed", "commission", "minimum", "slippage", "fraction-of-cent", "all"],
)
def test_the_order_size_counts_every_fee(fee_changes: dict[str, Any], cost: Decimal) -> None:
    capital = cost * 50
    at = judge(costly(fee_changes, capital_reference_eur=float(capital), limits=ROOMY))
    assert at.result == "ACCEPTE", failed(at)
    under = float(capital - Decimal("0.01"))
    over = judge(costly(fee_changes, capital_reference_eur=under, limits=ROOMY))
    assert failed(over) == {"max_order_pct": "ordre trop gros"}


def test_a_foreign_order_pays_the_conversion() -> None:
    facts = book_data()["instruments"]["FICT-ACME"] | {"currency": "USD"}
    book = book_data(instruments={"FICT-ACME": facts}, fx={"USD": rate("1")})
    usd = {"instrument__currency": "USD", "instrument__venue": "XNYS"}
    conversion = fees(fx_conversion_bps=100)  # 12.345 EUR on 1 234.50 EUR, so 12.35
    capital = float((GROSS + Decimal("12.35")) * 50)
    at = judge(costly(conversion, capital_reference_eur=capital, limits=ROOMY), book, **usd)
    assert at.result == "ACCEPTE"
    over = costly(conversion, capital_reference_eur=capital - 0.01, limits=ROOMY)
    assert failed(judge(over, book, **usd)) == {"max_order_pct": "ordre trop gros"}


def test_the_position_counts_the_order_s_fees() -> None:
    # 20 held x 120 + 1 238.74 = 3 638.74 EUR: 5 % of 72 774.80 EUR.
    at = judge(costly(SOME_FEES, capital_reference_eur=72_774.8))
    assert at.result == "ACCEPTE"
    over = judge(costly(SOME_FEES, capital_reference_eur=72_774.79))
    assert failed(over) == {"max_position_pct": "la position au-delà de la limite"}


def test_the_position_counts_the_fees_of_the_open_buys() -> None:
    # An open buy of 1 at 0.01 EUR costs 0.01 + 3.01 = 3.02 EUR with these fees.
    book = book_data(open_orders=(ORDER | {"side": "BUY"},))
    with_open = Decimal("3638.74") + Decimal("0.01") + OPEN_FEES
    capital = float(with_open * 20)
    assert judge(costly(SOME_FEES, capital_reference_eur=capital), book).result == "ACCEPTE"
    over = judge(costly(SOME_FEES, capital_reference_eur=capital - 0.01), book)
    assert failed(over) == {"max_position_pct": "la position au-delà de la limite"}


# Each fee in the cash: no leverage, fees included ------------------------------------------


@pytest.mark.parametrize(
    ("cash", "ok"), [("1238.74", True), ("1238.73", False)], ids=["at", "over"]
)
def test_a_buy_must_be_paid_with_its_fees(cash: str, ok: bool) -> None:
    got = judge(costly(SOME_FEES), book_data(cash_eur=Decimal(cash)))
    assert failed(got) == ({} if ok else {"leverage": LEVERAGE})


def test_an_open_buy_commits_its_fees() -> None:
    buy = (ORDER | {"side": "BUY"},)
    book = book_data(cash_eur=SOME_COST + Decimal("0.01") + OPEN_FEES, open_orders=buy)
    assert judge(costly(SOME_FEES), book).result == "ACCEPTE"
    short = book_data(cash_eur=SOME_COST + OPEN_FEES, open_orders=buy)
    assert failed(judge(costly(SOME_FEES), short)) == {"leverage": LEVERAGE}


def test_an_open_sale_commits_its_fees() -> None:
    # An open sale of 1 at 0.01 EUR brings 0.01 EUR in once filled, not before: its fees,
    # 3.01 EUR, are committed, what it brings in is not.
    sale = ORDER | {"side": "SELL"}
    book = book_data(cash_eur=SOME_COST + OPEN_FEES, open_orders=(sale,))
    assert judge(costly(SOME_FEES), book).result == "ACCEPTE"
    short = book_data(cash_eur=SOME_COST + OPEN_FEES - Decimal("0.01"), open_orders=(sale,))
    assert failed(judge(costly(SOME_FEES), short)) == {"leverage": LEVERAGE}


def test_an_accepted_buy_not_yet_in_the_book_commits_its_fees() -> None:
    book = book_data(cash_eur=SOME_COST * 2)
    assert judge(costly(SOME_FEES), book, journaled=(accepted(1),)).result == "ACCEPTE"
    short = book_data(cash_eur=SOME_COST * 2 - Decimal("0.01"))
    got = judge(costly(SOME_FEES), short, journaled=(accepted(1),))
    assert failed(got) == {"leverage": LEVERAGE}


def test_a_sale_whose_fees_exceed_what_it_brings_needs_cash() -> None:
    """A sale of 1 at 123.45 EUR with a 200 EUR fee: 76.55 EUR to pay from the cash."""
    book = book_data(holdings={"FICT-ACME": 1})
    heavy = fees(fixed_fee_eur=200)
    at = judge(
        costly(heavy),
        book_data(holdings={"FICT-ACME": 1}, cash_eur=Decimal("76.55")),
        side="SELL",
        quantity=1,
    )
    assert at.result == "ACCEPTE", failed(at)
    over = judge(costly(heavy), book | {"cash_eur": Decimal("76.54")}, side="SELL", quantity=1)
    assert failed(over) == {"leverage": LEVERAGE}


@pytest.mark.parametrize(("cash", "ok"), [("4", True), ("3.99", False)], ids=["at", "over"])
def test_a_sale_is_credited_at_its_limit_not_at_the_last_price(cash: str, ok: bool) -> None:
    """m1: a sale of 1 at a limit of 1 EUR, last price 120, with a 5 EUR fee, may fill at
    1 EUR: 4 EUR of fees to pay from the cash, not none."""
    book = book_data(holdings={"FICT-ACME": 1}, cash_eur=Decimal(cash))
    sale = {"side": "SELL", "quantity": 1, "limit_price": Decimal("1.00")}
    got = judge(costly({"fixed_fee_eur": 5}), book, **sale)
    assert failed(got) == ({} if ok else {"leverage": LEVERAGE})


def test_a_sale_pays_its_commission_on_the_higher_price() -> None:
    """The fees are bounded at the higher of the limit and the last price, the proceeds at the
    limit: 10 % of 120 = 12 EUR of commission, 1 EUR brought in, 11 EUR needed."""
    book = book_data(holdings={"FICT-ACME": 1}, cash_eur=Decimal("11"))
    sale = {"side": "SELL", "quantity": 1, "limit_price": Decimal("1.00")}
    assert judge(costly({"commission_pct": 10}), book, **sale).result == "ACCEPTE"
    short = book | {"cash_eur": Decimal("10.99")}
    assert failed(judge(costly({"commission_pct": 10}), short, **sale)) == {"leverage": LEVERAGE}


def test_open_buys_beyond_the_cash_refuse_even_a_sale_without_fees() -> None:
    """m8, kept on purpose: the account would already be borrowing."""
    book = book_data(cash_eur=Decimal("0"), open_orders=(ORDER | {"side": "BUY"},))
    assert failed(judge(book=book, side="SELL")) == {"leverage": LEVERAGE}


def test_a_sale_whose_fees_it_covers_needs_no_cash() -> None:
    got = judge(costly(SOME_FEES), book_data(cash_eur=Decimal(0)), side="SELL")
    assert got.result == "ACCEPTE"


def test_a_sale_is_sized_with_its_fees() -> None:
    facts = book_data()["instruments"]["FICT-ACME"] | {"last_price": Decimal("200")}
    book = book_data(instruments={"FICT-ACME": facts}, holdings={"FICT-ACME": 10})
    # 10 x 200 = 2 000 EUR, plus 1 + 2 + 2 = 2 005 EUR: 2 % of 100 250 EUR.
    assert judge(costly(SOME_FEES, capital_reference_eur=100_250), book, side="SELL").result == (
        "ACCEPTE"
    )
    over = judge(costly(SOME_FEES, capital_reference_eur=100_249.99), book, side="SELL")
    assert failed(over) == {"max_order_pct": "ordre trop gros"}


def test_no_fee_figure_reaches_the_result() -> None:
    got = judge(costly(SOME_FEES, capital_reference_eur=10_000_000))
    checks = {check.name: check for check in got.checks}
    for name in (*COSTED, "max_orders_per_hour", "idempotence"):
        assert checks[name].value == MASKED, name
    text = got.model_dump_json()
    for figure in ("1238", "4.24", "1.24"):
        assert figure not in text, figure


# The orders of a rolling hour --------------------------------------------------------------


@pytest.mark.parametrize(("done", "ok"), [(1, True), (2, False)], ids=["last", "over"])
def test_the_orders_of_the_hour_the_book_counts(done: int, ok: bool) -> None:
    got = judge(book=book_data(orders_last_hour=done, orders_today=0))  # at most 2 an hour
    assert failed(got) == ({} if ok else {"max_orders_per_hour": "trop d'ordres dans l'heure"})


def test_an_order_accepted_in_the_hour_counts() -> None:
    sale = accepted(1, side="SELL", quantity=1)
    assert judge(journaled=(sale,), book=book_data(orders_today=0)).result == "ACCEPTE"
    two = (sale, accepted(2, side="SELL", quantity=1))
    got = judge(journaled=two, book=book_data(orders_today=0))
    assert failed(got) == {"max_orders_per_hour": "trop d'ordres dans l'heure"}  # 0 + 2 + 1 > 2


@pytest.mark.parametrize(
    ("ago", "counted"),
    [
        (timedelta(hours=1), True),  # the first instant of the hour is in it
        (timedelta(hours=1, microseconds=1), False),
    ],
    ids=["at", "before"],
)
def test_the_hour_rolls_to_the_microsecond(ago: timedelta, counted: bool) -> None:
    sales = tuple(accepted(n, side="SELL", quantity=1, decided_at=NOW - ago) for n in (1, 2))
    roomy_day = config(limits=LIMITS | {"max_orders_per_day": 10})
    got = judge(roomy_day, book_data(orders_today=0), journaled=sales)
    assert failed(got) == ({"max_orders_per_hour": "trop d'ordres dans l'heure"} if counted else {})


def test_the_hour_crosses_midnight() -> None:
    """At 00:10, the orders accepted at 23:50 the day before still count in the hour."""
    now = datetime(2026, 10, 18, 0, 10, tzinfo=PARIS)
    sales = tuple(
        accepted(n, side="SELL", quantity=1, decided_at=now - timedelta(minutes=20)) for n in (1, 2)
    )
    facts = book_data()["instruments"]["FICT-ACME"] | {"priced_at": now - timedelta(minutes=5)}
    book = book_data(
        as_of=now - timedelta(minutes=1),
        day=now.date(),
        instruments={"FICT-ACME": facts},
        orders_today=0,
    )
    got = judge(
        book=book,
        now=now,
        journaled=sales,
        created_at=now - timedelta(minutes=2),
        decision_date=now.date(),
        price_source__as_of=now - timedelta(minutes=3),
    )
    assert failed(got) == {"max_orders_per_hour": "trop d'ordres dans l'heure"}


@pytest.mark.parametrize(
    "order",
    [
        accepted(1, intent_sha256="b" * 64),  # known to the book
        accepted(0),  # this very intent, judged again
    ],
    ids=["in-the-book", "itself"],
)
def test_an_order_the_hour_does_not_count(order: JournaledOrder) -> None:
    one_left = book_data(orders_last_hour=1, orders_today=0, known_intents=frozenset({"b" * 64}))
    assert judge(book=one_left, journaled=(order,)).result == "ACCEPTE"


def test_an_order_journaled_after_the_decision_counts_in_the_hour() -> None:
    """A clock set back: the acceptance is counted all the same (the conservative side)."""
    one_left = book_data(orders_last_hour=1, orders_today=0)
    later = accepted(1, side="SELL", quantity=1, decided_at=NOW + timedelta(seconds=1))
    got = judge(book=one_left, journaled=(later,))
    assert failed(got) == {"max_orders_per_hour": "trop d'ordres dans l'heure"}


def test_a_whole_cost_block_still_to_write_refuses() -> None:
    got = judge(config(trading_costs="A_DEFINIR"))
    assert failed(got) == dict.fromkeys(COSTED, "trading_costs vaut A_DEFINIR (R7, R10)")


def test_an_order_journaled_twice_counts_once_in_the_hour() -> None:
    sale = accepted(1, side="SELL", quantity=1)
    got = judge(book=book_data(orders_today=0), journaled=(sale, sale))
    assert got.result == "ACCEPTE"


@pytest.mark.parametrize(
    ("value", "reason"),
    [*BAD_NUMBERS, (2.5, " : nombre entier attendu (float)")],
)
def test_a_bad_hourly_cap_refuses(value: Any, reason: str) -> None:
    got = judge(raw({"max_orders_per_hour": value}))
    assert failed(got) == {"max_orders_per_hour": f"max_orders_per_hour{reason}"}


def test_the_hourly_limit_recorded_is_that_of_live_yaml() -> None:
    checks = {check.name: check for check in judge().checks}
    assert checks["max_orders_per_hour"].limit == "2"
    assert checks["max_cited_price_age_s"].limit == "86400 s"


def test_the_hourly_cap_needs_no_time_zone() -> None:
    got = judge(raw(timezone="A_DEFINIR"))
    assert "max_orders_per_hour" not in failed(got)


# The age of the last prices ----------------------------------------------------------------


def _cited(age: timedelta) -> dict[str, Any]:
    return {"price_source__as_of": NOW - age, "created_at": NOW - timedelta(seconds=1)}


@pytest.mark.parametrize(("age_s", "ok"), [(600, True), (600.000001, False)], ids=["at", "over"])
def test_a_cited_price_older_than_its_bound_refuses(age_s: float, ok: bool) -> None:
    got = judge(config(max_cited_price_age_s=600), **_cited(timedelta(seconds=age_s)))
    assert failed(got) == ({} if ok else {"max_cited_price_age_s": "cours cité trop ancien"})


def test_the_cited_price_bound_reaches_no_price_of_the_book() -> None:
    """M1: each bound has its own reach. A tight cited bound leaves the book's prices to
    ``max_book_age_s``; a loose one does not stretch them (tested with the book)."""
    got = judge(config(max_cited_price_age_s=31), **_cited(timedelta(seconds=30)))
    assert got.result == "ACCEPTE"  # the book's price is 5 minutes old, its bound 10


def test_every_price_of_the_book_is_bounded() -> None:
    stale = book_data()["instruments"]["FICT-ACME"] | {"priced_at": NOW - timedelta(hours=2)}
    book = book_data(instruments=book_data()["instruments"] | {"FICT-OTHER": stale})
    got = judge(config(max_cited_price_age_s=3_600), book, **_cited(timedelta(seconds=30)))
    assert failed(got) == {"max_book_age_s": "trop ancien : cours de FICT-OTHER"}


def test_the_default_intent_cites_a_close_older_than_an_hour() -> None:
    got = judge(config(max_cited_price_age_s=3_600))
    assert failed(got) == {"max_cited_price_age_s": "cours cité trop ancien"}


@pytest.mark.parametrize(("value", "reason"), BAD_NUMBERS)
def test_a_bad_price_age_limit_refuses(value: Any, reason: str) -> None:
    got = judge(raw(max_cited_price_age_s=value))
    assert failed(got) == {"max_cited_price_age_s": f"max_cited_price_age_s{reason}"}


def test_the_loader_reads_the_new_values_without_coercion() -> None:
    base = {k: v for k, v in LIVE.items() if k not in ("trading_costs", "max_cited_price_age_s")}
    loaded = LiveConfig.model_validate(base)
    assert (
        loaded.trading_costs,
        loaded.max_cited_price_age_s,
        loaded.limits.max_orders_per_hour,
    ) == (
        None,
        None,
        2,
    )
    for bad in (
        {"max_cited_price_age_s": 0},
        {"max_cited_price_age_s": "60"},
        {"trading_costs": NO_FEES | {"slippage_bps": "5"}},
        {"trading_costs": NO_FEES | {"commission_pct": -0.1}},
        {"trading_costs": NO_FEES | {"commission_pct": 100.5}},
        {"trading_costs": NO_FEES | {"fx_conversion_bps": 10_001}},
        {"trading_costs": NO_FEES | {"fixed_fee_eur": float("nan")}},
        {"trading_costs": NO_FEES | {"rebate": 1}},
        {"limits": LIMITS | {"max_orders_per_hour": True}},
        {"limits": LIMITS | {"max_orders_per_hour": 2.0}},
        {"limits": LIMITS | {"max_orders_per_hour": -1}},
    ):
        with pytest.raises(ValueError, match="validation error"):
            LiveConfig.model_validate(base | bad)
    marked = LiveConfig.model_validate(
        base | {"limits": LIMITS | {"max_orders_per_hour": "A_DEFINIR"}}
    )
    assert marked.limits.max_orders_per_hour == "A_DEFINIR"


def test_the_fingerprint_of_an_accepted_order_is_its_own() -> None:
    assert accepted(3).intent_sha256 == fingerprint(make_intent(3))


def test_the_loader_keeps_a_whole_cost_block_marker() -> None:
    marked = LiveConfig.model_validate(LIVE | {"trading_costs": "A_VERIFIER"})
    assert marked.trading_costs == "A_VERIFIER"
