"""Client for the public Energy-Charts API (Fraunhofer ISE)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import aiohttp

from .const import API_URL

TIMEOUT = aiohttp.ClientTimeout(total=30)


class EnergyChartsError(Exception):
    """The API could not be reached or returned something unusable."""


class NoDataError(EnergyChartsError):
    """The API has no prices for the requested period."""


class RateLimitError(EnergyChartsError):
    """The API asked us to slow down."""

    def __init__(self, retry_after: int) -> None:
        """Remember how long to wait."""
        super().__init__(f"Rate limited, retry in {retry_after} s")
        self.retry_after = retry_after


@dataclass(frozen=True, slots=True)
class MarketInterval:
    """Market price of one interval in EUR/kWh; times are in UTC."""

    start: datetime
    end: datetime
    price: float


@dataclass(frozen=True, slots=True)
class MarketData:
    """Day-ahead prices of a bidding zone."""

    intervals: tuple[MarketInterval, ...]
    time_zone: ZoneInfo
    license: str


def parse(payload: dict[str, Any]) -> MarketData:
    """Parse an API response."""
    try:
        if "".join(payload["unit"].split()) != "EUR/MWh":
            raise EnergyChartsError(f"Unexpected unit {payload['unit']}")
        length = timedelta(minutes=payload["interval_minutes"])
        prices = {
            datetime.fromisoformat(row["timestamp"]).astimezone(UTC): float(price)
            for row in payload["data"]
            if (price := row["values"]["day_ahead_price"]) is not None
        }
        time_zone = ZoneInfo(payload["timezone"])
        data_license = str(payload.get("license", ""))
    except (KeyError, TypeError, ValueError, AttributeError) as err:
        raise EnergyChartsError(f"Unexpected response: {err!r}") from err
    if not prices:
        raise NoDataError("No prices in the response")
    intervals = tuple(
        MarketInterval(start, start + length, prices[start] / 1000)
        for start in sorted(prices)
    )
    return MarketData(intervals, time_zone, data_license)


async def fetch_prices(
    session: aiohttp.ClientSession, zone: str, now: datetime
) -> MarketData:
    """Fetch yesterday's to tomorrow's prices in one request.

    One more day on each side of the UTC date covers the zone's local today and
    tomorrow whatever its time zone. The API leaves out unpublished days.
    """
    today = now.astimezone(UTC).date()
    params = {
        "bzn": zone,
        "start": (today - timedelta(days=1)).isoformat(),
        "end": (today + timedelta(days=2)).isoformat(),
    }
    try:
        async with session.get(API_URL, params=params, timeout=TIMEOUT) as response:
            if response.status == 429:
                retry_after = response.headers.get("Retry-After", "")
                raise RateLimitError(int(retry_after) if retry_after.isdigit() else 60)
            if response.status == 404:
                raise NoDataError(f"No prices for {zone}")
            response.raise_for_status()
            payload = await response.json()
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        raise EnergyChartsError(f"Request failed: {err!r}") from err
    return parse(payload)
