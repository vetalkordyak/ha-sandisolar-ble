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

_LOGGER = logging.getLogger(__name__)
DOMAIN = "sandisolar_ble"
PLATFORMS = ["sensor"]
BLOCKS = [(0, 60), (120, 50), (320, 40)]  # input registers


def s16(v: int) -> int:
    return v - 65536 if v > 32767 else v


def u32(r: dict, a: int) -> int:
    return (r[a] << 16) | r[a + 1]


def decode(r: dict) -> dict:
    return {
        "status": r[0],
        "fault": r[32],
        "warning": r[33],
        "grid_voltage": r[42] / 10,
        "grid_current": s16(r[43]) / 10,
        "grid_frequency": r[51] / 100,
        "eps_frequency": r[54] / 100,
        "eps_voltage": r[55] / 10,
        "battery_voltage": r[127] / 10,
        "battery_soc": r[128],
        "battery_current": s16(r[141]) / 100,
        "battery_temperature": s16(r[142]) / 10,
        "bms_max_charge_current": r[143] / 10,
        "bms_max_discharge_current": r[144] / 10,
        "battery_soh": r[152],
        "power_from_grid": u32(r, 320) / 10,
        "load_power": u32(r, 330) / 10,
        "eps_power": u32(r, 334) / 10,
        "battery_discharge_power": u32(r, 349) / 10,
        "battery_charge_power": u32(r, 351) / 10,
    }


class Coordinator(DataUpdateCoordinator[dict]):
    def __init__(self, hass: HomeAssistant, logger_name: str) -> None:
        super().__init__(hass, _LOGGER, name=f"{DOMAIN} {logger_name}", update_interval=timedelta(seconds=60))
        self.logger_name = logger_name

    def _device(self):
        for info in bluetooth.async_discovered_service_info(self.hass, connectable=True):
            if info.name == self.logger_name:
                return info.device
        return None

    async def _async_update_data(self) -> dict:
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
            regs: dict[int, int] = {}
            for start, count in BLOCKS:
                for i, v in enumerate(await reader.read(start, count)):
                    regs[start + i] = v
            return decode(regs)
        except Exception as err:  # noqa: BLE001
            raise UpdateFailed(f"read: {err}") from err
        finally:
            await client.disconnect()


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = Coordinator(hass, entry.data["logger"])
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
