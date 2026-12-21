"""Day-ahead electricity prices from Energy-Charts."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .coordinator import PricesConfigEntry, PricesCoordinator
from .services import async_setup_services

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: PricesConfigEntry) -> bool:
    """Set up one bidding zone."""
    coordinator = PricesCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coordinator.async_start_clock()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: PricesConfigEntry) -> bool:
    """Unload one bidding zone."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
