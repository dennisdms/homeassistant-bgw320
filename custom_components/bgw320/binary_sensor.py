"""Binary sensor platform for the BGW320 integration."""

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import BGW320ConfigEntry, BGW320StatsCoordinator
from .entity import BGW320RouterEntity

INTERNET = BinarySensorEntityDescription(
    key="internet",
    translation_key="internet",
    device_class=BinarySensorDeviceClass.CONNECTIVITY,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BGW320ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the internet connection sensor."""
    data = entry.runtime_data
    if (router_info := data.devices.router_info) is not None:
        async_add_entities(
            [BGW320InternetSensor(data.stats, router_info.mac, INTERNET)]
        )


class BGW320InternetSensor(
    BGW320RouterEntity[BGW320StatsCoordinator], BinarySensorEntity
):
    """Whether the router's broadband connection is up."""

    @property
    def is_on(self) -> bool:
        """Return True if the broadband connection is up."""
        return self.coordinator.data.broadband.is_up
