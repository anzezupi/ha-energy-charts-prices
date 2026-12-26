"""Constants for Energy-Charts Prices."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "energy_charts_prices"

API_URL: Final = "https://api.energy-charts.info/v2/price"

# Backup while Energy-Charts is down: SMARD.de (Bundesnetzagentur), whose market
# numbers cover these zones only.
BACKUP_URL: Final = "https://www.smard.de/app/chart_data"
BACKUP_MARKETS: Final = {
    "AT": 4170, "BE": 4996, "CH": 259, "CZ": 261, "DE-LU": 4169, "DK1": 252,
    "DK2": 253, "FR": 254, "HU": 262, "IT-North": 255, "NL": 256, "NO2": 4997,
    "PL": 257, "SI": 260,
}  # fmt: skip

CONF_ZONE: Final = "zone"
CONF_SURCHARGE_PERCENT: Final = "surcharge_percent"
CONF_SURCHARGE: Final = "surcharge"
CONF_GRID_FEE: Final = "grid_fee"
CONF_VAT: Final = "vat"
CONF_WINDOW_HOURS: Final = "window_hours"

DEFAULT_WINDOW_HOURS: Final = 3.0

UNIT_PRICE: Final = "EUR/kWh"

SERVICE_GET_CHEAPEST_WINDOW: Final = "get_cheapest_window"

# The API also lists discontinued and border-only zones; those are left out.
ZONES: Final = [
    "AT", "BE", "BG", "CH", "CZ", "DE-LU", "DK1", "DK2", "EE", "ES", "FI",
    "FR", "GR", "HR", "HU", "IT-Calabria", "IT-Centre-North",
    "IT-Centre-South", "IT-North", "IT-Sardinia", "IT-Sicily", "IT-South",
    "LT", "LV", "ME", "NL", "NO1", "NO2", "NO3", "NO4", "NO5", "PL", "PT",
    "RO", "RS", "SE1", "SE2", "SE3", "SE4", "SI", "SK",
]  # fmt: skip

# First guess in the config flow for countries whose zone differs from the code.
COUNTRY_ZONES: Final = {
    "DE": "DE-LU",
    "LU": "DE-LU",
    "DK": "DK1",
    "IT": "IT-North",
    "NO": "NO1",
    "SE": "SE3",
}
