"""Config flow: bidding zone, then the household's tariff."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
from homeassistant.util import dt as dt_util

from .api import (
    EnergyChartsError,
    NoDataError,
    RateLimitError,
    fetch_backup,
    fetch_prices,
)
from .const import (
    CONF_GRID_FEE,
    CONF_SURCHARGE,
    CONF_SURCHARGE_PERCENT,
    CONF_VAT,
    CONF_WINDOW_HOURS,
    CONF_ZONE,
    COUNTRY_ZONES,
    DEFAULT_WINDOW_HOURS,
    DOMAIN,
    UNIT_PRICE,
    ZONES,
)


def _number(
    minimum: float, maximum: float, step: float | str, unit: str
) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(
            min=minimum,
            max=maximum,
            step=step,
            unit_of_measurement=unit,
            mode=NumberSelectorMode.BOX,
        )
    )


TARIFF_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_SURCHARGE_PERCENT, default=0): _number(0, 100, "any", "%"),
        vol.Required(CONF_SURCHARGE, default=0): _number(-1, 1, "any", UNIT_PRICE),
        vol.Required(CONF_GRID_FEE, default=0): _number(0, 1, "any", UNIT_PRICE),
        vol.Required(CONF_VAT, default=0): _number(0, 100, "any", "%"),
        vol.Required(CONF_WINDOW_HOURS, default=DEFAULT_WINDOW_HOURS): _number(
            0.25, 12, 0.25, "h"
        ),
    }
)


class PricesConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a bidding zone."""

    VERSION = 1

    _zone: str

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> PricesOptionsFlow:
        """Return the options flow."""
        return PricesOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose the zone and check that it has prices."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._zone = user_input[CONF_ZONE]
            await self.async_set_unique_id(self._zone)
            self._abort_if_unique_id_configured()
            session = async_get_clientsession(self.hass)
            try:
                try:
                    await fetch_prices(session, self._zone, dt_util.utcnow())
                except EnergyChartsError as err:
                    try:
                        await fetch_backup(session, self._zone, dt_util.utcnow())
                    except EnergyChartsError:
                        raise err from None
            except NoDataError:
                errors["base"] = "no_data"
            except RateLimitError:
                errors["base"] = "rate_limited"
            except EnergyChartsError:
                errors["base"] = "cannot_connect"
            else:
                return await self.async_step_tariff()

        country = self.hass.config.country or ""
        guess = COUNTRY_ZONES.get(country, country)
        schema = vol.Schema(
            {
                vol.Required(CONF_ZONE): SelectSelector(
                    SelectSelectorConfig(
                        options=ZONES, mode=SelectSelectorMode.DROPDOWN
                    )
                )
            }
        )
        suggested = user_input or ({CONF_ZONE: guess} if guess in ZONES else {})
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
        )

    async def async_step_tariff(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Enter what the supplier and the grid add to the market price."""
        if user_input is not None:
            return self.async_create_entry(
                title=f"Energy-Charts {self._zone}",
                data={CONF_ZONE: self._zone},
                options=user_input,
            )
        return self.async_show_form(step_id="tariff", data_schema=TARIFF_SCHEMA)


class PricesOptionsFlow(OptionsFlowWithReload):
    """Change the tariff later."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the tariff form."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                TARIFF_SCHEMA, self.config_entry.options
            ),
        )
