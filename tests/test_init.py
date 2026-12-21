"""Tests of the entities, the action and recovery from outages."""

from __future__ import annotations

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError

from custom_components.energy_charts_prices.const import API_URL, DOMAIN
from custom_components.energy_charts_prices.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .conftest import payload

PREFIX = "sensor.energy_charts_si_"
CHEAP = round((0.02 * 1.1 + 0.03) * 1.22, 5)
NORMAL = round((0.1 * 1.1 + 0.03) * 1.22, 5)


def value(hass: HomeAssistant, key: str) -> str:
    """Return the state of a sensor."""
    return hass.states.get(PREFIX + key).state


async def setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Load the entry."""
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def advance(hass: HomeAssistant, freezer: FrozenDateTimeFactory, to: str) -> None:
    """Move time and run what is due."""
    freezer.move_to(to)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


@pytest.mark.freeze_time("2026-12-21T01:50:00+01:00")
async def test_entities_follow_the_clock(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Prices and the cheapest window change on time without a new request."""
    aioclient_mock.get(API_URL, json=payload("2026-12-20", 3))
    await setup(hass, entry)
    params = aioclient_mock.mock_calls[0][1].query
    assert dict(params) == {"bzn": "SI", "start": "2026-12-20", "end": "2026-12-23"}

    assert float(value(hass, "current_price")) == NORMAL
    assert float(value(hass, "next_price")) == CHEAP
    assert float(value(hass, "market_price")) == 0.1
    assert float(value(hass, "lowest_price_today")) == CHEAP
    assert float(value(hass, "highest_price_today")) == NORMAL
    assert value(hass, "cheapest_window_start") == "2026-12-21T01:00:00+00:00"
    assert (
        hass.states.get("binary_sensor.energy_charts_si_cheapest_window").state == "off"
    )
    current = hass.states.get(PREFIX + "current_price")
    assert current.attributes["unit_of_measurement"] == "EUR/kWh"
    assert len(current.attributes["today"]) == len(current.attributes["tomorrow"]) == 96
    assert current.attributes["today"][0]["start"] == "2026-12-21T00:00:00+01:00"

    await advance(hass, freezer, "2026-12-21T02:00:01+01:00")
    assert float(value(hass, "current_price")) == CHEAP
    assert (
        hass.states.get("binary_sensor.energy_charts_si_cheapest_window").state == "on"
    )

    await advance(hass, freezer, "2026-12-21T05:00:01+01:00")
    assert (
        hass.states.get("binary_sensor.energy_charts_si_cheapest_window").state == "off"
    )
    assert value(hass, "cheapest_window_start") == "2026-12-22T01:00:00+00:00"
    assert aioclient_mock.call_count == 1

    assert (
        len((await async_get_config_entry_diagnostics(hass, entry))["intervals"]) == 288
    )
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.freeze_time("2026-12-21T14:00:00+01:00")
async def test_outage(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Known prices survive an outage; without a current price nothing is shown."""
    aioclient_mock.get(API_URL, json=payload("2026-12-21", 1))
    await setup(hass, entry)
    assert value(hass, "average_price_tomorrow") == "unknown"
    assert (
        hass.states.get(
            "binary_sensor.energy_charts_si_tomorrow_s_prices_available"
        ).state
        == "off"
    )

    aioclient_mock.clear_requests()
    aioclient_mock.get(API_URL, status=429, headers={"Retry-After": "1200"})
    await advance(hass, freezer, "2026-12-21T14:20:00+01:00")
    assert float(value(hass, "current_price")) == NORMAL
    assert entry.runtime_data.update_interval >= timedelta(seconds=1200)

    await advance(hass, freezer, "2026-12-22T00:00:01+01:00")
    assert value(hass, "current_price") == "unavailable"

    aioclient_mock.clear_requests()
    aioclient_mock.get(API_URL, json=payload("2026-12-22", 1))
    await advance(hass, freezer, "2026-12-22T01:00:00+01:00")
    assert float(value(hass, "current_price")) == NORMAL


async def test_setup_retry(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """Setup is retried when the API is down."""
    aioclient_mock.get(API_URL, status=500)
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_RETRY


@pytest.mark.freeze_time("2026-12-21T12:07:00+01:00")
async def test_action(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """The action respects its limits."""

    async def call(**data: str) -> dict:
        return await hass.services.async_call(
            DOMAIN, "get_cheapest_window", data, blocking=True, return_response=True
        )

    aioclient_mock.get(API_URL, json=payload("2026-12-21", 2))
    await setup(hass, entry)
    assert await call(duration="02:00:00") == {
        "start": "2026-12-22T02:00:00+01:00",
        "end": "2026-12-22T04:00:00+01:00",
        "average_price": CHEAP,
    }
    result = await call(duration="02:00:00", latest_end="2026-12-21 20:10:00")
    assert result["start"] == "2026-12-21T12:15:00+01:00"
    result = await call(duration="01:00:00", earliest_start="2026-12-22 04:00:00")
    assert result["start"] == "2026-12-22T04:00:00+01:00"
    with pytest.raises(ServiceValidationError):
        await call(duration="02:00:00", latest_end="2026-12-21 13:00:00")
    with pytest.raises(ServiceValidationError):
        await call(duration="02:00:00", config_entry_id="missing")
