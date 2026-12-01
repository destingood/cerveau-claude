"""The live Risk Gate against an oracle written apart, on orders drawn near every limit (B353).

The oracle recomputes each limit in fractions, from the same plain values: the gate accepts an
order if and only if the oracle finds it within every limit, fees and slippage included and
rounded up to the cent (R10), the orders of the rolling hour counted, in euros or in a foreign
currency. A sale is judged on the worst cash it may leave: what it brings in at its limit, less
its fees at the higher of its limit and the last price. Drawn faults (a marker, a missing,
infinite, zero or negative value, a permission switched on, an instrument off the whitelist, a
book of another day or too old, a last price of the book too old, a cited price too old, a fee
unknown) must always refuse. Derandomized, so that the CI replays the same cases.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from fractions import Fraction
from typing import Any

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from core.config.loader import LiveAllow, LiveConfig, LiveLimits, LiveTradingCosts
from core.finance.model import PARIS
from core.risk_gate.live import JournaledOrder, LiveBook, evaluate_live, fingerprint
from tests.execution_cases import make_intent

NOW = datetime(2026, 10, 17, 14, 10, tzinfo=PARIS)
COMMON: dict[str, Any] = {
    "derandomize": True,
    "deadline": None,
    "database": None,
    "suppress_health_check": [HealthCheck.too_slow],
}
MAIN = settings(max_examples=3_000, **COMMON)
MIN_SHARE = 0.2  # of each outcome among the cases drawn without a fault
PCTS = ("max_order_pct", "max_position_pct", "max_daily_loss_pct")
FAULTS = (
    "marker",
    "absent",
    "infinite",
    "zero",
    "negative",
    "allow",
    "whitelist",
    "disabled",
    "day",
    "timezone",
    "stale",
    "price",
    "cited",
    "fee",
)
CENT = Decimal("0.01")
KEYS = (
    *PCTS,
    "max_orders_per_day",
    "max_orders_per_hour",
    "capital_reference_eur",
    "max_book_age_s",
    "max_cited_price_age_s",
)
FEES = tuple(LiveTradingCosts.model_fields)
PRICE_AGE = {False: 120, True: 601}  # seconds; the fault "price" is a second over the book's
VENUES = {"EUR": "XPAR", "USD": "XNYS"}


@dataclass(frozen=True)
class World:
    side: str
    quantity: int
    currency: str
    eur_per_unit: Decimal  # 1 for the euro
    limit_price: Decimal
    last_price: Decimal
    held: int
    open_buy: int  # shares of the same instrument still to buy, at the limit price
    open_sell: int
    accepted: int  # shares of a buy the gate accepted today, not yet in the book (M4)
    cash: Decimal
    day_pnl: Decimal
    orders_today: int
    orders_last_hour: int
    fees: dict[str, float]
    capital: float
    limits: dict[str, Any]
    fault: str | None
    fault_key: str


def _cents(low: int, high: int) -> st.SearchStrategy[Decimal]:
    return st.integers(low, high).map(lambda n: Decimal(n) * CENT)


@st.composite
def worlds(draw: st.DrawFn) -> World:
    currency = draw(st.sampled_from(("EUR", "USD")))
    side = draw(st.sampled_from(("BUY", "SELL")))
    last_price = draw(_cents(100, 10_000))
    # A sale often limited under the last price: it may fill at its limit (m1).
    low_limit = side == "SELL" and draw(st.booleans())
    limit_price = draw(_cents(1, 100) if low_limit else _cents(100, 10_000))
    accepted = draw(st.integers(0, 10))
    orders_last_hour = draw(st.integers(0, 3))
    # The hourly cap near the count: met exactly, crossed by one, or with room.
    hour_cap = orders_last_hour + bool(accepted) + draw(st.integers(0, 4))
    world = World(
        side=side,
        quantity=draw(st.integers(1, 30)),
        currency=currency,
        eur_per_unit=Decimal(1) if currency == "EUR" else draw(_cents(50, 200)),
        limit_price=limit_price,
        last_price=last_price,
        held=draw(st.integers(0, 200)),
        open_buy=draw(st.integers(0, 10)),
        open_sell=draw(st.integers(0, 10)),
        accepted=accepted,
        # Often roomy: a sale needs cash too, for the fees of the open orders (R10).
        cash=draw(_cents(0, 5_000_000) | _cents(500_000, 5_000_000)),
        day_pnl=draw(_cents(-100_000, 100_000)),
        orders_today=draw(st.integers(0, 2)),
        orders_last_hour=orders_last_hour,
        fees={
            "fixed_fee_eur": draw(st.integers(0, 500)) / 100,
            "commission_pct": draw(st.integers(0, 100)) / 100,
            "min_commission_eur": draw(st.integers(0, 500)) / 100,
            "slippage_bps": float(draw(st.integers(0, 100))),
            "fx_conversion_bps": float(draw(st.integers(0, 200))),
        },
        capital=draw(st.integers(50_000, 500_000).map(float)),
        limits={
            **{name: draw(st.integers(50, 10_000).map(lambda n: n / 100)) for name in PCTS},
            "max_orders_per_day": draw(st.integers(2, 8)),
            "max_orders_per_hour": max(hour_cap, 1),
        },
        fault=draw(st.none() | st.sampled_from(FAULTS)),
        fault_key=draw(st.sampled_from(KEYS)),
    )
    # Near the limit the fees decide (m7): the cash a cent around what the order needs, or the
    # capital a euro around what its size needs, both computed by the oracle's own sums.
    tight = draw(st.sampled_from((None, "cash", "capital")))
    sums = _sums(world)
    if tight == "cash":
        cash = sums.cash_needed + Fraction(draw(st.integers(-2, 2)), 100)
        world = replace(world, cash=Decimal(math.ceil(max(cash, Fraction(0)) * 100)) * CENT)
    elif tight == "capital":
        capital = math.ceil(sums.cost * 100 / Fraction(str(world.limits["max_order_pct"])))
        world = replace(world, capital=float(max(capital + draw(st.integers(-1, 1)), 1)))
    return world


@dataclass(frozen=True)
class _Sums:
    """The oracle's sums for a world, in euros."""

    cost: Fraction  # the order, fees included
    buying: Fraction  # what the open and accepted buys may still cost
    committed: Fraction  # the cash the open orders hold
    cash_needed: Fraction  # the least cash that pays the order: for a sale, its worst case


def _sums(world: World) -> _Sums:
    rate = Fraction(world.eur_per_unit)
    limit, last = Fraction(world.limit_price) * rate, Fraction(world.last_price) * rate
    amount = world.quantity * max(limit, last)
    cost = amount + _fee(world, amount)
    buys = [n * limit for n in (world.open_buy, world.accepted) if n]
    buying = sum((g + _fee(world, g) for g in buys), Fraction(0))
    committed = buying + (_fee(world, world.open_sell * limit) if world.open_sell else 0)
    if world.side == "BUY":
        needed = committed + cost
    else:
        # The worst the sale may leave: filled at its limit, charged at the higher price.
        needed = committed + max(_fee(world, amount) - world.quantity * limit, Fraction(0))
    return _Sums(cost, buying, committed, needed)


def _live(world: World) -> LiveConfig:
    limits: dict[str, Any] = dict(world.limits)
    fields: dict[str, Any] = {
        "enabled": True,
        "broker": "courtier-de-test",
        "allow": {"leverage": False, "short_selling": False, "derivatives": False},
        "instruments_whitelist": ["FICT-ACME"],
        "capital_reference_eur": world.capital,
        "timezone": "Europe/Paris",
        "max_book_age_s": 600,
        "max_cited_price_age_s": 86_400,  # make_intent cites the close of the day before
    }
    fees: dict[str, Any] = dict(world.fees)
    bad = {
        "marker": "A_DEFINIR",
        "absent": None,
        "infinite": float("inf"),
        "zero": 0,
        "negative": -1,
    }
    if world.fault in bad:
        target = limits if world.fault_key in limits else fields
        target[world.fault_key] = bad[world.fault]
    elif world.fault == "allow":
        fields["allow"] = fields["allow"] | {"short_selling": True}
    elif world.fault == "whitelist":
        fields["instruments_whitelist"] = ["FICT-OTHER"]
    elif world.fault == "disabled":
        fields["enabled"] = False
    elif world.fault == "timezone":
        fields["timezone"] = "A_DEFINIR"
    elif world.fault == "cited":
        fields["max_cited_price_age_s"] = 3_600  # the cited close is 20 h 30 old
    elif world.fault == "fee":
        fees[FEES[KEYS.index(world.fault_key) % len(FEES)]] = -0.01
    fields["allow"] = LiveAllow.model_construct(**fields["allow"])
    return LiveConfig.model_construct(
        limits=LiveLimits.model_construct(**limits),
        trading_costs=LiveTradingCosts.model_construct(**fees),
        **fields,
    )


def _book(world: World) -> LiveBook:
    orders = [
        {"symbol": "FICT-ACME", "side": side, "remaining": n, "limit_price": world.limit_price}
        for side, n in (("BUY", world.open_buy), ("SELL", world.open_sell))
        if n
    ]
    as_of = NOW - timedelta(seconds=601 if world.fault == "stale" else 60)
    fx = {}
    if world.currency != "EUR":
        fx = {world.currency: {"eur_per_unit": world.eur_per_unit, "as_of": as_of}}
    return LiveBook.model_validate(
        {
            "as_of": as_of,
            "day": date(2026, 10, 16) if world.fault == "day" else date(2026, 10, 17),
            "instruments": {
                "FICT-ACME": {
                    "asset_class": "equity",
                    "currency": world.currency,
                    "last_price": world.last_price,
                    "priced_at": min(
                        as_of, NOW - timedelta(seconds=PRICE_AGE[world.fault == "price"])
                    ),
                }
            },
            "fx": fx,
            "holdings": {"FICT-ACME": world.held} if world.held else {},
            "open_orders": tuple(orders),
            "cash_eur": world.cash,
            "day_pnl_eur": world.day_pnl,
            "orders_today": world.orders_today,
            "orders_last_hour": world.orders_last_hour,
        }
    )


def _journaled(world: World) -> tuple[JournaledOrder, ...]:
    if not world.accepted:
        return ()
    order = {
        "intent_sha256": fingerprint(make_intent(1)),
        "decided_at": NOW - timedelta(minutes=3),
        "symbol": "FICT-ACME",
        "side": "BUY",
        "quantity": world.accepted,
        "limit_price": world.limit_price,
        "currency": world.currency,
    }
    return (JournaledOrder.model_validate(order),)


def _up(amount: Fraction) -> Fraction:
    """Rounded up to the cent: what a broker charges for a fraction of a cent."""
    return Fraction(math.ceil(amount * 100), 100)


def _fee(world: World, gross: Fraction) -> Fraction:
    """The most an order of ``gross`` euros pays in fees and slippage, part by part."""
    fee = {name: Fraction(str(value)) for name, value in world.fees.items()}
    parts = [
        fee["fixed_fee_eur"],
        max(gross * fee["commission_pct"] / 100, fee["min_commission_eur"]),
        gross * fee["slippage_bps"] / 10_000,
    ]
    if world.currency != "EUR":
        parts.append(gross * fee["fx_conversion_bps"] / 10_000)
    return sum((_up(part) for part in parts), Fraction(0))


def within_every_limit(world: World) -> bool:
    """The oracle, in fractions: the order, fees included, keeps within each limit of
    ``live.yaml``. Each open order, and the buy accepted, pays its own fees; every price is
    turned into euros at the book's rate."""
    rate = Fraction(world.eur_per_unit)
    capital = Fraction(str(world.capital))
    pct = {name: Fraction(str(world.limits[name])) for name in PCTS}
    limit, last = Fraction(world.limit_price) * rate, Fraction(world.last_price) * rate
    amount = world.quantity * max(limit, last)
    cost = amount + _fee(world, amount)
    buys = [n * limit for n in (world.open_buy, world.accepted) if n]
    buying = sum((g + _fee(world, g) for g in buys), Fraction(0))
    committed = buying + (_fee(world, world.open_sell * limit) if world.open_sell else 0)
    cash = Fraction(world.cash)
    loss = max(-Fraction(world.day_pnl), Fraction(0))
    if world.side == "BUY":
        position = world.held * last + buying + cost
        sized = position * 100 <= pct["max_position_pct"] * capital
        covered = committed + cost <= cash
    else:
        sized = True
        # The worst cash the sale may leave: filled at its limit, charged at the higher price.
        worst = cash - committed + world.quantity * limit - _fee(world, amount)
        covered = (
            world.quantity <= world.held - world.open_sell and committed <= cash and worst >= 0
        )
    counted = bool(world.accepted)  # accepted three minutes ago: today and in the hour
    return (
        cost * 100 <= pct["max_order_pct"] * capital
        and sized
        and covered
        and loss * 100 < pct["max_daily_loss_pct"] * capital
        and world.orders_today + counted + 1 <= world.limits["max_orders_per_day"]
        and world.orders_last_hour + counted + 1 <= world.limits["max_orders_per_hour"]
    )


def test_no_order_beyond_a_limit_is_ever_accepted() -> None:
    seen: Counter[str] = Counter()

    @MAIN
    @given(worlds())
    def agree(world: World) -> None:
        intent = make_intent(
            0,
            side=world.side,
            quantity=world.quantity,
            limit_price=world.limit_price,
            instrument__currency=world.currency,
            instrument__venue=VENUES[world.currency],
        )
        got = evaluate_live(
            intent, _live(world), _book(world), now=NOW, journaled=_journaled(world)
        )
        if world.fault is not None:
            assert got.result == "REFUSE", world
            assert got.quantity == 0
            seen[f"fault:{world.fault}"] += 1
            return
        want = "ACCEPTE" if within_every_limit(world) else "REFUSE"
        assert got.result == want, world
        assert got.quantity == (world.quantity if want == "ACCEPTE" else 0)
        seen[want] += 1
        if want == "ACCEPTE":
            seen[f"accepted:{world.side}:{world.currency}"] += 1
        if world.limits["max_orders_per_hour"] == world.orders_last_hour + bool(world.accepted):
            seen["hour:crossed"] += 1  # refused by the hour alone, or with others
        if world.side == "SELL" and world.limit_price < world.last_price:
            seen["sale-under-last"] += 1

    agree()
    # A generator drifting to one outcome, or never drawing a fault, would prove nothing.
    clean = seen["ACCEPTE"] + seen["REFUSE"]
    assert seen["ACCEPTE"] >= MIN_SHARE * clean, seen
    assert seen["REFUSE"] >= MIN_SHARE * clean, seen
    assert all(seen[f"fault:{fault}"] >= 10 for fault in FAULTS), seen
    # The new points are drawn often enough to be proved: foreign orders accepted on both
    # sides, the hourly cap crossed, sales limited under the last price (m7).
    for key in ("BUY:USD", "SELL:USD", "BUY:EUR", "SELL:EUR"):
        assert seen[f"accepted:{key}"] >= 10, seen
    assert seen["hour:crossed"] >= 100, seen
    assert seen["sale-under-last"] >= 100, seen
