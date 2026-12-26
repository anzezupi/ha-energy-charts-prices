"""Tests of the config and options flows."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util

from custom_components.energy_charts_prices.const import API_URL, DOMAIN

from .conftest import OPTIONS, mock_backup, mock_backup_down, payload


def today() -> dict:
    """Prices around the present."""
    return payload(dt_util.utcnow().date().isoformat(), 2)


@pytest.mark.parametrize(
    ("response", "error"),
    [
        ({"status": 404}, "no_data"),
        ({"status": 429}, "rate_limited"),
        ({"status": 500}, "cannot_connect"),
        ({"text": "not json"}, "cannot_connect"),
    ],
)
async def test_flow(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    response: dict,
    error: str,
) -> None:
    """An error is shown and the flow can be finished afterwards."""
    hass.config.country = "SI"
    aioclient_mock.get(API_URL, **response)
    mock_backup_down(aioclient_mock)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    key = next(iter(result["data_schema"].schema))
    assert key.description == {"suggested_value": "SI"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"zone": "SI"}
    )
    assert result["errors"] == {"base": error}

    aioclient_mock.clear_requests()
    aioclient_mock.get(API_URL, json=today())
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"zone": "SI"}
    )
    assert result["step_id"] == "tariff"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], OPTIONS)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"zone": "SI"}
    assert result["options"] == OPTIONS
    await hass.async_block_till_done()


async def test_flow_in_outage(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A zone can be added while only the backup works."""
    aioclient_mock.get(API_URL, status=503)
    mock_backup(aioclient_mock, dt_util.utcnow().date().isoformat(), 2)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data={"zone": "SI"}
    )
    assert result["step_id"] == "tariff"


async def test_already_configured(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """A zone can be added once."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data={"zone": "SI"}
    )
    assert result["reason"] == "already_configured"


async def test_options_apply_at_once(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """Changing the tariff reloads the entry."""
    aioclient_mock.get(API_URL, json=today())
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {**OPTIONS, "vat": 0, "window_hours": 1.5}
    )
    await hass.async_block_till_done()
    assert entry.runtime_data.tariff.vat == 0
    assert entry.runtime_data.window.total_seconds() == 5400


def test_translations_match() -> None:
    """Both languages have the same keys."""

    def keys(node: object) -> object:
        return {k: keys(v) for k, v in node.items()} if isinstance(node, dict) else None

    folder = Path(__file__).parents[1] / f"custom_components/{DOMAIN}/translations"
    english, slovenian = (
        json.loads((folder / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in ("en", "sl")
    )
    assert keys(english) == keys(slovenian)
