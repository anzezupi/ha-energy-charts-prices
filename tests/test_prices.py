"""Tests of parsing and price calculations."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from custom_components.energy_charts_prices.api import (
    EnergyChartsError,
    NoDataError,
    parse,
)
from custom_components.energy_charts_prices.coordinator import (
    POLL_BEFORE_PUBLISHING,
    POLL_COMPLETE,
    POLL_WAITING,
    next_poll,
)
from custom_components.energy_charts_prices.prices import (
    PriceBook,
    Tariff,
    cheapest_window,
)

from .conftest import LJUBLJANA, payload


def local(text: str) -> datetime:
    """Read a Slovenian time."""
    return datetime.fromisoformat(text).replace(tzinfo=LJUBLJANA)


def test_tariff() -> None:
    """Margin, surcharge, grid fee and VAT add up."""
    tariff = Tariff(10, 0.01, 0.02, 22)
    assert tariff.total(0.1) == pytest.approx((0.1 + 0.01 + 0.03) * 1.22)
    assert tariff.total(-0.1) == pytest.approx((-0.1 + 0.01 + 0.03) * 1.22)
    assert Tariff().total(0.1) == 0.1


@pytest.mark.parametrize(
    ("day", "count"), [("2026-12-21", 96), ("2026-03-29", 92), ("2026-10-25", 100)]
)
def test_days_with_clock_changes(day: str, count: int) -> None:
    """A local day has 23, 24 or 25 hours."""
    book = PriceBook(parse(payload(day, 2)), Tariff())
    now = local(f"{day}T12:00")
    assert len(book.today(now)) == count
    assert len(book.tomorrow(now)) == 96
    assert book.at(now).start == now.astimezone(UTC)


def test_window_stays_put_during_the_day() -> None:
    """Today's window is kept until it ends, then tomorrow's is shown."""
    three = timedelta(hours=3)
    book = PriceBook(parse(payload("2026-12-21", 2)), Tariff())
    for now in ("2026-12-21T00:00", "2026-12-21T04:45"):
        window = book.daily_window(local(now), three)
        assert window.start == local("2026-12-21T02:00")
        assert window.end == local("2026-12-21T05:00")
        assert window.average == pytest.approx(0.02)
    window = book.daily_window(local("2026-12-21T05:00"), three)
    assert window.start == local("2026-12-22T02:00")

    book = PriceBook(parse(payload("2026-12-21", 1)), Tariff())
    assert book.daily_window(local("2026-12-21T05:00"), three) is None


def test_window_does_not_cross_gaps() -> None:
    """Missing prices are never treated as free."""
    data = payload("2026-12-21", 1)
    del data["data"][12]  # 3:00
    book = PriceBook(parse(data), Tariff())
    window = cheapest_window(book.intervals, timedelta(hours=3))
    assert window.start == local("2026-12-21T03:15")
    assert cheapest_window(book.intervals, timedelta(hours=22)) is None
    # A length that is not a multiple of the interval is averaged exactly.
    window = cheapest_window(book.intervals, timedelta(minutes=110))
    assert window.end - window.start == timedelta(minutes=110)


def test_parse_errors() -> None:
    """Unusable responses are reported, null prices are skipped."""
    with pytest.raises(EnergyChartsError, match="unit"):
        parse(payload("2026-12-21", 1, unit="PLN / MWh"))
    with pytest.raises(EnergyChartsError):
        parse({"detail": "error"})
    with pytest.raises(NoDataError):
        parse(payload("2026-12-21", 1, data=[]))
    data = payload("2026-12-21", 1)
    data["data"][0]["values"]["day_ahead_price"] = None
    assert len(parse(data).intervals) == 95


def test_polling() -> None:
    """The API is asked often only while tomorrow's prices are due."""
    today = PriceBook(parse(payload("2026-12-21", 1)), Tariff())
    both = PriceBook(parse(payload("2026-12-21", 2)), Tariff())
    assert next_poll(today, local("2026-12-21T09:00")) == POLL_BEFORE_PUBLISHING
    assert next_poll(today, local("2026-12-21T13:00")) == POLL_WAITING
    assert next_poll(both, local("2026-12-21T13:00")) == POLL_COMPLETE
