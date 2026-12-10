"""SANDISOLAR / Aohai inverter over the stock logger's BLE (read-only)."""
from __future__ import annotations

import logging
from datetime import timedelta

from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .protocol import Reader
from .registers import HOLDING_BLOCKS, INPUT_BLOCKS, decode, identity

_LOGGER = logging.getLogger(__name__)
DOMAIN = "sandisolar_ble"
PLATFORMS = ["sensor"]
# Bluetooth links through proxies drop now and then. Keep the last values for
# this many failed polls in a row before the sensors become unavailable.
MAX_MISSED_POLLS = 3
# Poll interval in seconds, changeable in the integration's options.
CONF_SCAN_INTERVAL = "scan_interval"
DEFAULT_SCAN_INTERVAL = 120


class Coordinator(DataUpdateCoordinator[dict]):
    def __init__(self, hass: HomeAssistant, logger_name: str, interval: int) -> None:
        super().__init__(hass, _LOGGER, name=f"{DOMAIN} {logger_name}", update_interval=timedelta(seconds=interval))
        self.logger_name = logger_name
        self.identity: dict[str, str | None] = {}
        self.raw_input: dict[int, int] = {}
        self.raw_holding: dict[int, int] = {}
        self.missed_polls = 0

    def _device(self):
        for info in bluetooth.async_discovered_service_info(self.hass, connectable=True):
            if info.name == self.logger_name:
                return info.device
        return None

    async def _async_update_data(self) -> dict:
        try:
            data = await self._fetch()
        except UpdateFailed as err:
            self.missed_polls += 1
            if self.data and self.missed_polls <= MAX_MISSED_POLLS:
                _LOGGER.debug("poll %s/%s failed, keeping last values: %s", self.missed_polls, MAX_MISSED_POLLS, err)
                return self.data
            raise
        if self.missed_polls:
            _LOGGER.debug("poll recovered after %s missed", self.missed_polls)
        self.missed_polls = 0
        return data

    async def _fetch(self) -> dict:
        device = self._device()
        if device is None:
            raise UpdateFailed(f"{self.logger_name} not seen by any connectable Bluetooth adapter/proxy")
        try:
            client = await establish_connection(BleakClientWithServiceCache, device, self.logger_name, max_attempts=3)
        except Exception as err:  # noqa: BLE001
            raise UpdateFailed(f"connect: {err}") from err
        try:
            reader = Reader(client, self.logger_name.encode())
            await reader.start()
            if not self.identity:
                holding: dict[int, int] = {}
                for start, count in HOLDING_BLOCKS:
                    try:
                        for i, v in enumerate(await reader.read(start, count, holding=True)):
                            holding[start + i] = v
                    except ValueError as err:
                        _LOGGER.debug("holding block %s+%s skipped: %s", start, count, err)
                self.identity = identity(holding) if holding else {"model": None}
                self.raw_holding = holding
            regs: dict[int, int] = {}
            for start, count in INPUT_BLOCKS:
                try:
                    values = await reader.read(start, count)
                except ValueError as err:  # e.g. Modbus exception: block not supported on this model
                    _LOGGER.debug("block %s+%s skipped: %s", start, count, err)
                    continue
                for i, v in enumerate(values):
                    regs[start + i] = v
            self.raw_input = regs
            return decode(regs)
        except Exception as err:  # noqa: BLE001
            raise UpdateFailed(f"read: {err}") from err
        finally:
            await client.disconnect()


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    coordinator = Coordinator(hass, entry.data["logger"], interval)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
