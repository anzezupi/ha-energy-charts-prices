"""Fixtures for Energy-Charts Prices tests."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant

from custom_components.energy_charts_prices.const import CONF_ZONE, DOMAIN

LJUBLJANA = ZoneInfo("Europe/Ljubljana")
OPTIONS = {
    "surcharge_percent": 10,
    "surcharge": 0.01,
    "grid_fee": 0.02,
    "vat": 22,
    "window_hours": 3,
}


def payload(first: str, days: int, **changes: Any) -> dict[str, Any]:
    """Build a v2 response: 100 EUR/MWh, but 20 from 2:00 to 5:00 local time."""
    start = datetime.fromisoformat(first).replace(tzinfo=LJUBLJANA)
    end = (start + timedelta(days=days)).timestamp()
    data = []
    moment = start.timestamp()
    while moment < end:
        local = datetime.fromtimestamp(moment, LJUBLJANA)
        price = 20.0 if 2 <= local.hour < 5 else 100.0
        data.append(
            {"timestamp": local.isoformat(), "values": {"day_ahead_price": price}}
        )
        moment += 900
    return {
        "timezone": "Europe/Ljubljana",
        "interval_minutes": 15,
        "unit": "EUR / MWh",
        "data": data,
        "license": "CC BY 4.0",
        **changes,
    }


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable loading custom integrations."""


@pytest.fixture
async def entry(hass: HomeAssistant) -> MockConfigEntry:
    """A configured zone in a Slovenian home."""
    await hass.config.async_set_time_zone("Europe/Ljubljana")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Energy-Charts SI",
        unique_id="SI",
        data={CONF_ZONE: "SI"},
        options=OPTIONS,
    )
    entry.add_to_hass(hass)
    return entry
