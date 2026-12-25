"""Base entity for the BGW320 router itself."""

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)

from .const import DOMAIN


class BGW320RouterEntity[CoordinatorT: DataUpdateCoordinator](
    CoordinatorEntity[CoordinatorT]
):
    """An entity on the router's own device."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: CoordinatorT, router_mac: str, description: EntityDescription
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{router_mac}_{description.key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, router_mac)})
