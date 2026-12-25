"""Tests for the BGW320 router sensors."""

from dataclasses import replace
from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest

from custom_components.bgw320.api import BGW320Broadband, BGW320CannotConnect
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er

from pytest_homeassistant_custom_component.common import MockConfigEntry

from .conftest import MOCK_BROADBAND, MOCK_ROUTER_INFO

PREFIX = "sensor.bgw320_505_"
INTERNET = "binary_sensor.bgw320_505_internet"


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _poll(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    router: AsyncMock,
    broadband: BGW320Broadband,
    seconds: float,
) -> None:
    """Poll again as if this many seconds had passed."""
    stats = entry.runtime_data.stats
    then, _ = stats._previous
    router.get_broadband.return_value = broadband
    with patch(
        "custom_components.bgw320.coordinator.monotonic", return_value=then + seconds
    ):
        await stats.async_refresh()
    await hass.async_block_till_done()


def _state(hass: HomeAssistant, entity_id: str) -> str:
    state = hass.states.get(entity_id)
    assert state is not None, entity_id
    return state.state


async def test_sensors(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_bgw320_router: AsyncMock,
) -> None:
    """Router sensors are enabled and sit on the router device."""
    await _setup(hass, mock_config_entry)

    assert _state(hass, INTERNET) == "on"
    assert float(_state(hass, PREFIX + "data_received")) == 467
    assert float(_state(hass, PREFIX + "data_sent")) == 81
    assert _state(hass, PREFIX + "receive_errors") == "0"
    assert _state(hass, PREFIX + "transmit_errors") == "0"
    assert _state(hass, PREFIX + "wi_fi_clients") == "1"
    # Counts the wired device as well.
    assert _state(hass, PREFIX + "connected_devices") == "2"
    # A speed needs two polls.
    assert _state(hass, PREFIX + "download_speed") == STATE_UNKNOWN

    entry = er.async_get(hass).async_get(PREFIX + "data_received")
    assert entry is not None
    assert entry.unique_id == f"{MOCK_ROUTER_INFO.mac}_data_received"
    device = dr.async_get(hass).async_get(entry.device_id)
    assert device is not None
    assert device.name == "BGW320-505"
    assert device.sw_version == "6.40.4"


async def test_speeds(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_bgw320_router: AsyncMock,
) -> None:
    """Speeds come from counter growth over the time between polls."""
    await _setup(hass, mock_config_entry)
    grown = replace(
        MOCK_BROADBAND,
        bytes_received=MOCK_BROADBAND.bytes_received + 375_000_000,
        bytes_sent=MOCK_BROADBAND.bytes_sent + 37_500_000,
    )
    await _poll(hass, mock_config_entry, mock_bgw320_router, grown, 30)

    download = hass.states.get(PREFIX + "download_speed")
    assert download is not None
    assert float(download.state) == pytest.approx(100)
    assert download.attributes["unit_of_measurement"] == "Mbit/s"
    assert float(_state(hass, PREFIX + "upload_speed")) == pytest.approx(10)


async def test_speed_unknown_after_counter_reset(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_bgw320_router: AsyncMock,
) -> None:
    """A router restart does not produce a negative speed."""
    await _setup(hass, mock_config_entry)
    reset = replace(MOCK_BROADBAND, bytes_received=1000, bytes_sent=1000)
    await _poll(hass, mock_config_entry, mock_bgw320_router, reset, 30)

    assert _state(hass, PREFIX + "download_speed") == STATE_UNKNOWN
    assert _state(hass, PREFIX + "upload_speed") == STATE_UNKNOWN


async def test_last_boot_is_stable(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_bgw320_router: AsyncMock,
) -> None:
    """The boot time ignores small wobbles but follows a restart."""
    await _setup(hass, mock_config_entry)
    first = _state(hass, PREFIX + "last_boot")

    mock_bgw320_router.get_router_info.return_value = replace(
        MOCK_ROUTER_INFO, uptime=MOCK_ROUTER_INFO.uptime + timedelta(seconds=5)
    )
    await _poll(hass, mock_config_entry, mock_bgw320_router, MOCK_BROADBAND, 30)
    assert _state(hass, PREFIX + "last_boot") == first

    mock_bgw320_router.get_router_info.return_value = replace(
        MOCK_ROUTER_INFO, uptime=timedelta(minutes=2)
    )
    await _poll(hass, mock_config_entry, mock_bgw320_router, MOCK_BROADBAND, 30)
    assert _state(hass, PREFIX + "last_boot") > first


async def test_internet_down(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_bgw320_router: AsyncMock,
) -> None:
    """The internet sensor turns off and missing counters become unknown."""
    await _setup(hass, mock_config_entry)
    down = BGW320Broadband(is_up=False)
    await _poll(hass, mock_config_entry, mock_bgw320_router, down, 30)

    assert _state(hass, INTERNET) == "off"
    assert _state(hass, PREFIX + "data_received") == STATE_UNKNOWN


async def test_statistics_failure_keeps_trackers(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_bgw320_router: AsyncMock,
) -> None:
    """If the statistics page fails, the device list still works."""
    mock_bgw320_router.get_broadband.side_effect = BGW320CannotConnect
    await _setup(hass, mock_config_entry)

    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert _state(hass, INTERNET) == STATE_UNAVAILABLE
    assert _state(hass, PREFIX + "data_received") == STATE_UNAVAILABLE
    assert _state(hass, PREFIX + "wi_fi_clients") == "1"
