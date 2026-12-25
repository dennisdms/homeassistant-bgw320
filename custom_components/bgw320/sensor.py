"""Sensor platform for the BGW320 integration."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfDataRate, UnitOfInformation
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import (
    BGW320ConfigEntry,
    BGW320DataUpdateCoordinator,
    BGW320Stats,
    BGW320StatsCoordinator,
)
from .entity import BGW320RouterEntity


@dataclass(frozen=True, kw_only=True)
class BGW320StatsSensorDescription(SensorEntityDescription):
    """Describes a sensor read from the router's statistics."""

    value_fn: Callable[[BGW320Stats], datetime | float | None]


@dataclass(frozen=True, kw_only=True)
class BGW320DevicesSensorDescription(SensorEntityDescription):
    """Describes a sensor read from the router's device list."""

    value_fn: Callable[[BGW320DataUpdateCoordinator], int]


STATS_SENSORS = (
    BGW320StatsSensorDescription(
        key="download_speed",
        translation_key="download_speed",
        device_class=SensorDeviceClass.DATA_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfDataRate.BYTES_PER_SECOND,
        suggested_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        suggested_display_precision=1,
        value_fn=lambda stats: stats.download_speed,
    ),
    BGW320StatsSensorDescription(
        key="upload_speed",
        translation_key="upload_speed",
        device_class=SensorDeviceClass.DATA_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfDataRate.BYTES_PER_SECOND,
        suggested_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        suggested_display_precision=1,
        value_fn=lambda stats: stats.upload_speed,
    ),
    BGW320StatsSensorDescription(
        key="data_received",
        translation_key="data_received",
        device_class=SensorDeviceClass.DATA_SIZE,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        suggested_unit_of_measurement=UnitOfInformation.GIGABYTES,
        suggested_display_precision=1,
        value_fn=lambda stats: stats.broadband.bytes_received,
    ),
    BGW320StatsSensorDescription(
        key="data_sent",
        translation_key="data_sent",
        device_class=SensorDeviceClass.DATA_SIZE,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        suggested_unit_of_measurement=UnitOfInformation.GIGABYTES,
        suggested_display_precision=1,
        value_fn=lambda stats: stats.broadband.bytes_sent,
    ),
    BGW320StatsSensorDescription(
        key="receive_errors",
        translation_key="receive_errors",
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda stats: stats.broadband.receive_errors,
    ),
    BGW320StatsSensorDescription(
        key="transmit_errors",
        translation_key="transmit_errors",
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda stats: stats.broadband.transmit_errors,
    ),
    BGW320StatsSensorDescription(
        key="last_boot",
        translation_key="last_boot",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda stats: stats.last_boot,
    ),
)

DEVICE_SENSORS = (
    BGW320DevicesSensorDescription(
        key="connected_devices",
        translation_key="connected_devices",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda coordinator: coordinator.connected_devices,
    ),
    BGW320DevicesSensorDescription(
        key="wifi_clients",
        translation_key="wifi_clients",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda coordinator: sum(
            device.is_connected for device in coordinator.data.values()
        ),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BGW320ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the router sensors."""
    data = entry.runtime_data
    if (router_info := data.devices.router_info) is None:
        return
    async_add_entities(
        [
            *(
                BGW320StatsSensor(data.stats, router_info.mac, description)
                for description in STATS_SENSORS
            ),
            *(
                BGW320DevicesSensor(data.devices, router_info.mac, description)
                for description in DEVICE_SENSORS
            ),
        ]
    )


class BGW320StatsSensor(BGW320RouterEntity[BGW320StatsCoordinator], SensorEntity):
    """A sensor read from the router's statistics."""

    entity_description: BGW320StatsSensorDescription

    @property
    def native_value(self) -> datetime | float | None:
        """Return the sensor value."""
        return self.entity_description.value_fn(self.coordinator.data)


class BGW320DevicesSensor(
    BGW320RouterEntity[BGW320DataUpdateCoordinator], SensorEntity
):
    """A sensor read from the router's device list."""

    entity_description: BGW320DevicesSensorDescription

    @property
    def native_value(self) -> int:
        """Return the sensor value."""
        return self.entity_description.value_fn(self.coordinator)
