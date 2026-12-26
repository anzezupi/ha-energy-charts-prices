"""Price calculations, independent of Home Assistant."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from .api import MarketData
from .const import CONF_GRID_FEE, CONF_SURCHARGE, CONF_SURCHARGE_PERCENT, CONF_VAT


@dataclass(frozen=True, slots=True)
class Tariff:
    """Turns the market price into what the household pays."""

    surcharge_percent: float = 0
    surcharge: float = 0
    grid_fee: float = 0
    vat: float = 0

    @classmethod
    def from_options(cls, options: Mapping[str, Any]) -> Tariff:
        """Create from config entry options."""
        return cls(
            options.get(CONF_SURCHARGE_PERCENT, 0),
            options.get(CONF_SURCHARGE, 0),
            options.get(CONF_GRID_FEE, 0),
            options.get(CONF_VAT, 0),
        )

    def total(self, market: float) -> float:
        """Return the final price in EUR/kWh."""
        # The margin is the supplier's, so a negative market price must not
        # turn it into a discount.
        margin = abs(market) * self.surcharge_percent / 100
        net = market + margin + self.surcharge + self.grid_fee
        return net * (1 + self.vat / 100)


@dataclass(frozen=True, slots=True)
class Interval:
    """One interval with both prices in EUR/kWh."""

    start: datetime
    end: datetime
    market: float
    total: float


@dataclass(frozen=True, slots=True)
class Window:
    """A contiguous period and its average price."""

    start: datetime
    end: datetime
    average: float


def cheapest_window(
    intervals: Sequence[Interval], duration: timedelta
) -> Window | None:
    """Return the cheapest gapless period that starts with an interval.

    The earliest one wins a tie. None if no period is long enough.
    """
    best: Window | None = None
    for first, begin in enumerate(intervals):
        end = begin.start + duration
        cursor = begin.start
        cost = 0.0
        for interval in intervals[first:]:
            if cursor >= end or interval.start != cursor:
                break
            cursor = min(interval.end, end)
            cost += interval.total * (cursor - interval.start).total_seconds()
        if cursor < end:
            continue
        average = cost / duration.total_seconds()
        if best is None or average < best.average - 1e-9:
            best = Window(begin.start, end, average)
    return best


class PriceBook:
    """The known prices of a zone with the household's tariff applied."""

    def __init__(self, data: MarketData, tariff: Tariff) -> None:
        """Apply the tariff."""
        self.time_zone = data.time_zone
        self.license = data.license
        self.source = data.source
        self.intervals = [
            Interval(i.start, i.end, i.price, tariff.total(i.price))
            for i in data.intervals
        ]

    def at(self, moment: datetime) -> Interval | None:
        """Return the interval that contains the moment."""
        return next((i for i in self.intervals if i.start <= moment < i.end), None)

    def _day(self, now: datetime, offset: int) -> list[Interval]:
        day: date = now.astimezone(self.time_zone).date() + timedelta(days=offset)
        return [
            i
            for i in self.intervals
            if i.start.astimezone(self.time_zone).date() == day
        ]

    def today(self, now: datetime) -> list[Interval]:
        """Return the intervals of the zone's today."""
        return self._day(now, 0)

    def tomorrow(self, now: datetime) -> list[Interval]:
        """Return the intervals of the zone's tomorrow, empty until published."""
        return self._day(now, 1)

    def daily_window(self, now: datetime, duration: timedelta) -> Window | None:
        """Return today's cheapest window, or tomorrow's once today's is over.

        It is chosen from the whole day, so it does not move as time passes.
        """
        window = cheapest_window(self.today(now), duration)
        if window and window.end > now:
            return window
        return cheapest_window(self.tomorrow(now), duration)
