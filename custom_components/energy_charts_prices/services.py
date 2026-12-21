"""Action that finds the cheapest time for an appliance."""

from __future__ import annotations

from datetime import datetime, timedelta

import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from .const import DOMAIN, SERVICE_GET_CHEAPEST_WINDOW
from .coordinator import PricesCoordinator
from .prices import cheapest_window

SCHEMA = vol.Schema(
    {
        vol.Optional("config_entry_id"): cv.string,
        vol.Required("duration"): vol.All(
            cv.positive_time_period,
            vol.Range(min=timedelta(minutes=1), max=timedelta(hours=24)),
        ),
        vol.Optional("earliest_start"): cv.datetime,
        vol.Optional("latest_end"): cv.datetime,
    }
)


def _coordinator(hass: HomeAssistant, entry_id: str | None) -> PricesCoordinator:
    entries = [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED and entry_id in (None, entry.entry_id)
    ]
    if len(entries) != 1:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="entry_required" if entries else "entry_not_found",
        )
    return entries[0].runtime_data


async def _get_cheapest_window(call: ServiceCall) -> ServiceResponse:
    """Return the cheapest window among the known future prices."""
    book = _coordinator(call.hass, call.data.get("config_entry_id")).data
    # Times without a zone are Home Assistant's local time.
    earliest = dt_util.utcnow()
    if "earliest_start" in call.data:
        earliest = max(earliest, dt_util.as_utc(call.data["earliest_start"]))
    duration: timedelta = call.data["duration"]
    intervals = [i for i in book.intervals if i.start >= earliest]
    if "latest_end" in call.data:
        latest: datetime = dt_util.as_utc(call.data["latest_end"])
        intervals = [i for i in intervals if i.start < latest]
        # Shorten the last interval so that a window can end inside it.
        if intervals and intervals[-1].end > latest:
            last = intervals.pop()
            intervals.append(type(last)(last.start, latest, last.market, last.total))
    window = cheapest_window(intervals, duration)
    if window is None:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="no_window"
        )
    return {
        "start": window.start.astimezone(book.time_zone).isoformat(),
        "end": window.end.astimezone(book.time_zone).isoformat(),
        "average_price": round(window.average, 5),
    }


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the action."""
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_CHEAPEST_WINDOW,
        _get_cheapest_window,
        schema=SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
