"""Base entity."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import PricesCoordinator


class PricesEntity(CoordinatorEntity[PricesCoordinator]):
    """An entity of one bidding zone."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: PricesCoordinator, description: EntityDescription
    ) -> None:
        """Attach to the zone's device."""
        super().__init__(coordinator)
        self.entity_description = description
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name=f"Energy-Charts {coordinator.zone}",
            manufacturer="Fraunhofer ISE",
            model="Day-ahead prices",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://www.energy-charts.info",
        )

    @property
    def attribution(self) -> str:
        """Name the source of the prices shown."""
        return f"Data: {self.coordinator.data.source}"

    @property
    def available(self) -> bool:
        """Without a price for this moment nothing here can be trusted."""
        return (
            super().available and self.coordinator.data.at(dt_util.utcnow()) is not None
        )
