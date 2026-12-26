"""Fetches prices and keeps entities on the current interval."""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
import random

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_utc_time_change
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import EnergyChartsError, RateLimitError, fetch_backup, fetch_prices
from .const import CONF_WINDOW_HOURS, CONF_ZONE, DEFAULT_WINDOW_HOURS, DOMAIN
from .prices import PriceBook, Tariff

_LOGGER = logging.getLogger(__name__)

# Tomorrow's prices usually appear around this local hour.
PUBLISHED_HOUR = 13

POLL_COMPLETE = timedelta(hours=6)
POLL_BEFORE_PUBLISHING = timedelta(hours=1)
POLL_WAITING = timedelta(minutes=15)
POLL_ERROR = timedelta(minutes=5)

type PricesConfigEntry = ConfigEntry[PricesCoordinator]


def next_poll(book: PriceBook, now: datetime) -> timedelta:
    """Return how long to wait: prices are published once a day."""
    if book.tomorrow(now):
        return POLL_COMPLETE
    if now.astimezone(book.time_zone).hour >= PUBLISHED_HOUR:
        return POLL_WAITING
    return POLL_BEFORE_PUBLISHING


class PricesCoordinator(DataUpdateCoordinator[PriceBook]):
    """Holds the prices of one bidding zone."""

    config_entry: PricesConfigEntry

    def __init__(self, hass: HomeAssistant, entry: PricesConfigEntry) -> None:
        """Read the settings."""
        self.zone: str = entry.data[CONF_ZONE]
        self.tariff = Tariff.from_options(entry.options)
        self.window = timedelta(
            hours=entry.options.get(CONF_WINDOW_HOURS, DEFAULT_WINDOW_HOURS)
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {self.zone}",
            update_interval=POLL_BEFORE_PUBLISHING,
        )

    def _poll_in(self, interval: timedelta) -> None:
        """Spread installations out so they do not all call at once."""
        self.update_interval = interval + timedelta(seconds=random.randint(0, 120))

    async def _async_update_data(self) -> PriceBook:
        """Fetch prices; in an outage keep the known ones or ask the backup."""
        now = dt_util.utcnow()
        session = async_get_clientsession(self.hass)
        try:
            data = await fetch_prices(session, self.zone, now)
        except EnergyChartsError as err:
            wait = POLL_ERROR
            if isinstance(err, RateLimitError):
                wait = max(wait, timedelta(seconds=err.retry_after))
            self._poll_in(wait)
            known = self.data if self.data and self.data.at(now) else None
            if known and next_poll(known, now) != POLL_WAITING:
                _LOGGER.debug("Keeping the known prices: %s", err)
                return known
            try:
                data = await fetch_backup(session, self.zone, now)
            except EnergyChartsError as backup_err:
                _LOGGER.debug("No help from the backup: %s", backup_err)
                if known:
                    return known
                raise UpdateFailed(str(err)) from err
            _LOGGER.debug("Using the backup source: %s", err)
            book = PriceBook(data, self.tariff)
            self._poll_in(max(wait, next_poll(book, now)))
            return book
        book = PriceBook(data, self.tariff)
        self._poll_in(next_poll(book, now))
        return book

    @callback
    def async_start_clock(self) -> None:
        """Refresh the entities whenever a new interval starts."""

        @callback
        def _tick(_now: datetime) -> None:
            self.async_update_listeners()

        self.config_entry.async_on_unload(
            async_track_utc_time_change(
                self.hass, _tick, minute=[0, 15, 30, 45], second=0
            )
        )
