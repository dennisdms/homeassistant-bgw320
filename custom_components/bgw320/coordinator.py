"""DataUpdateCoordinator for the BGW320 integration."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
import logging
from time import monotonic

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    BGW320Broadband,
    BGW320CannotConnect,
    BGW320Device,
    BGW320Router,
    BGW320RouterInfo,
)
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

SCAN_INTERVAL = timedelta(seconds=30)

# The router reports uptime in whole seconds, so the derived boot time wobbles.
BOOT_TIME_TOLERANCE = timedelta(minutes=1)

type BGW320ConfigEntry = ConfigEntry[BGW320RuntimeData]


@dataclass
class BGW320RuntimeData:
    """Coordinators for one router."""

    devices: BGW320DataUpdateCoordinator
    stats: BGW320StatsCoordinator


@dataclass
class BGW320Stats:
    """Router metrics from one poll."""

    broadband: BGW320Broadband
    last_boot: datetime | None = None
    download_speed: float | None = None
    upload_speed: float | None = None


class BGW320DataUpdateCoordinator(DataUpdateCoordinator[dict[str, BGW320Device]]):
    """Coordinator that polls the BGW320 router for connected Wi-Fi devices."""

    config_entry: BGW320ConfigEntry
    router_info: BGW320RouterInfo | None
    router_device_id: str | None
    connected_devices: int

    def __init__(self, hass: HomeAssistant, entry: BGW320ConfigEntry) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL,
            config_entry=entry,
        )
        self.router = BGW320Router(
            async_get_clientsession(hass),
            entry.data[CONF_HOST],
        )
        self.router_info = None
        self.router_device_id = None
        self.connected_devices = 0

    async def _async_update_data(self) -> dict[str, BGW320Device]:
        """Fetch the current list of Wi-Fi connected devices."""
        try:
            if self.router_info is None:
                info = await self.router.get_router_info()
                self.router_info = replace(info, mac=format_mac(info.mac))
            devices = await self.router.get_devices()
        except BGW320CannotConnect as err:
            raise UpdateFailed(str(err)) from err
        # Counts wired devices too; only Wi-Fi devices are tracked.
        self.connected_devices = sum(device.is_connected for device in devices)
        return {
            (mac := format_mac(device.mac)): replace(device, mac=mac)
            for device in devices
            if device.is_wifi
        }


def _rate(current: int | None, previous: int | None, elapsed: float) -> float | None:
    """Return bytes per second, or None when the counter is missing or was reset."""
    if current is None or previous is None or current < previous or elapsed <= 0:
        return None
    return (current - previous) / elapsed


class BGW320StatsCoordinator(DataUpdateCoordinator[BGW320Stats]):
    """Coordinator that polls the router's own metrics.

    Separate from the device list so that a problem with the statistics pages
    leaves the device trackers working.
    """

    config_entry: BGW320ConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: BGW320ConfigEntry, router: BGW320Router
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN} statistics",
            update_interval=SCAN_INTERVAL,
            config_entry=entry,
        )
        self.router = router
        self._previous: tuple[float, BGW320Broadband] | None = None
        self._last_boot: datetime | None = None

    async def _async_update_data(self) -> BGW320Stats:
        """Fetch the router's status and work out traffic speeds."""
        try:
            info, (now, broadband) = await asyncio.gather(
                self.router.get_router_info(), self._get_broadband()
            )
        except BGW320CannotConnect as err:
            raise UpdateFailed(str(err)) from err

        stats = BGW320Stats(broadband, last_boot=self._boot_time(info.uptime))
        if self._previous is not None:
            then, previous = self._previous
            stats.download_speed = _rate(
                broadband.bytes_received, previous.bytes_received, now - then
            )
            stats.upload_speed = _rate(
                broadband.bytes_sent, previous.bytes_sent, now - then
            )
        self._previous = (now, broadband)
        return stats

    async def _get_broadband(self) -> tuple[float, BGW320Broadband]:
        """Return the WAN counters with the time they were read."""
        broadband = await self.router.get_broadband()
        return monotonic(), broadband

    def _boot_time(self, uptime: timedelta | None) -> datetime | None:
        """Return the boot time, unchanged while it stays within tolerance."""
        if uptime is None:
            return self._last_boot
        boot = (dt_util.utcnow() - uptime).replace(microsecond=0)
        if (
            self._last_boot is None
            or abs(boot - self._last_boot) > BOOT_TIME_TOLERANCE
        ):
            self._last_boot = boot
        return self._last_boot
