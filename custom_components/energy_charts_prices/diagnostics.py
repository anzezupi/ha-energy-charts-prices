"""Diagnostics; nothing in them is private."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import PricesConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: PricesConfigEntry
) -> dict[str, Any]:
    """Return the settings and the known prices."""
    coordinator = entry.runtime_data
    return {
        "zone": coordinator.zone,
        "options": dict(entry.options),
        "last_update_success": coordinator.last_update_success,
        "update_interval": str(coordinator.update_interval),
        "source": coordinator.data.source,
        "time_zone": str(coordinator.data.time_zone),
        "intervals": [
            [i.start.isoformat(), i.end.isoformat(), i.market, round(i.total, 5)]
            for i in coordinator.data.intervals
        ],
    }
