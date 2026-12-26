"""Fixtures for Energy-Charts Prices tests."""

from __future__ import annotations

from datetime import datetime, timedelta
import re
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from homeassistant.core import HomeAssistant

from custom_components.energy_charts_prices.const import (
    BACKUP_URL,
    CONF_ZONE,
    DOMAIN,
)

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


def mock_backup(mocker: AiohttpClientMocker, first: str, days: int) -> None:
    """Serve the prices of payload() as the weekly files of SMARD.de.

    The rest of the last week is null, as it is before prices are published.
    """
    series = {
        datetime.fromisoformat(row["timestamp"]): row["values"]["day_ahead_price"]
        for row in payload(first, days)["data"]
    }
    monday = min(series) - timedelta(days=min(series).weekday())
    weeks = []
    while monday <= max(series):
        following = monday + timedelta(days=7)
        week = int(monday.timestamp() * 1000)
        weeks.append(week)
        rows = [
            [int(t.timestamp() * 1000), p]
            for t, p in series.items()
            if monday <= t < following
        ]
        rows.append([rows[-1][0] + 900_000, None])
        mocker.get(
            f"{BACKUP_URL}/260/DE/260_DE_quarterhour_{week}.json",
            json={"series": rows},
        )
        monday = following
    old = weeks[0] - 14 * 86_400_000
    mocker.get(
        f"{BACKUP_URL}/260/DE/index_quarterhour.json",
        json={"timestamps": [old, *weeks]},
    )


def mock_backup_down(mocker: AiohttpClientMocker) -> None:
    """Make SMARD.de fail as well."""
    mocker.get(re.compile(re.escape(BACKUP_URL)), status=503)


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
