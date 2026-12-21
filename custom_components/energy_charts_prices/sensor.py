"""Price sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import UNIT_PRICE
from .coordinator import PricesConfigEntry, PricesCoordinator
from .entity import PricesEntity
from .prices import Interval

PARALLEL_UPDATES = 0

type Value = float | datetime | None
type Reading = tuple[Value, dict[str, Any]]


@dataclass(frozen=True, kw_only=True)
class PriceSensorDescription(SensorEntityDescription):
    """A sensor and how to read its value and attributes at a given moment."""

    read: Callable[[PricesCoordinator, datetime], Reading]


def _local(coordinator: PricesCoordinator, moment: datetime) -> str:
    return moment.astimezone(coordinator.data.time_zone).isoformat()


def _rows(coordinator: PricesCoordinator, intervals: list[Interval]) -> list[dict]:
    return [
        {
            "start": _local(coordinator, i.start),
            "end": _local(coordinator, i.end),
            "price": round(i.total, 5),
        }
        for i in intervals
    ]


def _current(coordinator: PricesCoordinator, now: datetime) -> Reading:
    book = coordinator.data
    interval = book.at(now)
    return interval.total if interval else None, {
        "today": _rows(coordinator, book.today(now)),
        "tomorrow": _rows(coordinator, book.tomorrow(now)),
        "data_license": book.license,
    }


def _market(coordinator: PricesCoordinator, now: datetime) -> Reading:
    interval = coordinator.data.at(now)
    return interval.market if interval else None, {}


def _next(coordinator: PricesCoordinator, now: datetime) -> Reading:
    interval = coordinator.data.at(now)
    following = coordinator.data.at(interval.end) if interval else None
    return following.total if following else None, {}


def _extreme(pick: Callable[..., Interval]) -> Callable[..., Reading]:
    def read(coordinator: PricesCoordinator, now: datetime) -> Reading:
        today = coordinator.data.today(now)
        if not today:
            return None, {}
        interval = pick(today, key=lambda i: i.total)
        return interval.total, {"start": _local(coordinator, interval.start)}

    return read


def _mean(intervals: list[Interval]) -> Reading:
    # All intervals of a response have the same length.
    if not intervals:
        return None, {}
    return sum(i.total for i in intervals) / len(intervals), {}


def _window(coordinator: PricesCoordinator, now: datetime) -> Reading:
    window = coordinator.data.daily_window(now, coordinator.window)
    if not window:
        return None, {}
    return window.start, {
        "end": _local(coordinator, window.end),
        "average_price": round(window.average, 5),
    }


def _price(
    key: str,
    read: Callable[..., Reading],
    state_class: SensorStateClass | None = None,
) -> PriceSensorDescription:
    return PriceSensorDescription(
        key=key,
        translation_key=key,
        native_unit_of_measurement=UNIT_PRICE,
        suggested_display_precision=4,
        state_class=state_class,
        read=read,
    )


SENSORS = (
    _price("current_price", _current, SensorStateClass.MEASUREMENT),
    _price("market_price", _market, SensorStateClass.MEASUREMENT),
    _price("next_price", _next),
    _price("lowest_today", _extreme(min)),
    _price("highest_today", _extreme(max)),
    _price("average_today", lambda c, now: _mean(c.data.today(now))),
    _price("average_tomorrow", lambda c, now: _mean(c.data.tomorrow(now))),
    PriceSensorDescription(
        key="cheapest_window_start",
        translation_key="cheapest_window_start",
        device_class=SensorDeviceClass.TIMESTAMP,
        read=_window,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PricesConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors."""
    async_add_entities(PriceSensor(entry.runtime_data, d) for d in SENSORS)


class PriceSensor(PricesEntity, SensorEntity):
    """A price or a time derived from prices."""

    entity_description: PriceSensorDescription
    # Two days of prices would bloat the database on every change.
    _unrecorded_attributes = frozenset({"today", "tomorrow", "data_license"})

    @property
    def native_value(self) -> Value:
        """Return the value for the current interval."""
        value, _ = self.entity_description.read(self.coordinator, dt_util.utcnow())
        return round(value, 5) if isinstance(value, float) else value

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the details."""
        return self.entity_description.read(self.coordinator, dt_util.utcnow())[1]
