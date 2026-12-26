"""Client for Energy-Charts (Fraunhofer ISE), with SMARD.de as the backup."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import aiohttp

from .const import API_URL, BACKUP_MARKETS, BACKUP_URL

TIMEOUT = aiohttp.ClientTimeout(total=30)

SOURCE = "Energy-Charts.info (Fraunhofer ISE)"
BACKUP_SOURCE = "Bundesnetzagentur | SMARD.de"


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
    source: str = SOURCE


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


async def _backup_json(session: aiohttp.ClientSession, path: str) -> Any:
    try:
        async with session.get(f"{BACKUP_URL}/{path}", timeout=TIMEOUT) as response:
            response.raise_for_status()
            return await response.json()
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        raise EnergyChartsError(f"Backup request failed: {err!r}") from err


async def fetch_backup(
    session: aiohttp.ClientSession, zone: str, now: datetime
) -> MarketData:
    """Fetch the same prices from SMARD.de, which serves them in weekly files."""
    if (market := BACKUP_MARKETS.get(zone)) is None:
        raise EnergyChartsError(f"No backup source for {zone}")
    first, last = now - timedelta(days=2), now + timedelta(days=2)
    prices: dict[datetime, float] = {}
    try:
        index = await _backup_json(session, f"{market}/DE/index_quarterhour.json")
        for week in index["timestamps"]:
            start = datetime.fromtimestamp(week / 1000, UTC)
            # The week in which summer time ends is an hour longer.
            if start > last or start + timedelta(days=7, hours=1) < first:
                continue
            series = await _backup_json(
                session, f"{market}/DE/{market}_DE_quarterhour_{week}.json"
            )
            for stamp, price in series["series"]:
                moment = datetime.fromtimestamp(stamp / 1000, UTC)
                if price is not None and first <= moment <= last:
                    prices[moment] = float(price)
    except (KeyError, TypeError, ValueError) as err:
        raise EnergyChartsError(f"Unexpected backup response: {err!r}") from err
    length = timedelta(minutes=15)
    if not any(start <= now < start + length for start in prices):
        raise NoDataError(f"The backup has no current price for {zone}")
    intervals = tuple(
        MarketInterval(start, start + length, prices[start] / 1000)
        for start in sorted(prices)
    )
    # All covered zones share Central European Time.
    return MarketData(intervals, ZoneInfo("Europe/Berlin"), "CC BY 4.0", BACKUP_SOURCE)
