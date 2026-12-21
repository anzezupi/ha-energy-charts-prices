"""Binary sensors for simple automations."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import PricesConfigEntry, PricesCoordinator
from .entity import PricesEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class PriceBinarySensorDescription(BinarySensorEntityDescription):
    """A binary sensor and how to read it at a given moment."""

    read: Callable[[PricesCoordinator, datetime], bool]


def _in_window(coordinator: PricesCoordinator, now: datetime) -> bool:
    window = coordinator.data.daily_window(now, coordinator.window)
    return window is not None and window.start <= now < window.end


BINARY_SENSORS = (
    PriceBinarySensorDescription(
        key="cheapest_window",
        translation_key="cheapest_window",
        read=_in_window,
    ),
    PriceBinarySensorDescription(
        key="tomorrow_available",
        translation_key="tomorrow_available",
        entity_category=EntityCategory.DIAGNOSTIC,
        read=lambda coordinator, now: bool(coordinator.data.tomorrow(now)),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PricesConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the binary sensors."""
    async_add_entities(PriceBinarySensor(entry.runtime_data, d) for d in BINARY_SENSORS)


class PriceBinarySensor(PricesEntity, BinarySensorEntity):
    """A yes/no fact about the prices."""

    entity_description: PriceBinarySensorDescription

    @property
    def is_on(self) -> bool:
        """Return the state right now."""
        return self.entity_description.read(self.coordinator, dt_util.utcnow())
