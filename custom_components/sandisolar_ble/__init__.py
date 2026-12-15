"""SANDISOLAR / Aohai inverter over the stock logger's BLE.

Reads by default. Optional, both off until the user enables them:
- changing a short list of inverter settings over Bluetooth (options; settings.py);
- switching the logger's Bluetooth back on through the vendor cloud when it has turned itself off
  (cloud account added with Reconfigure; cloud.py).
"""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .const import CONF_CLOUD_PASSWORD_HASH, CONF_CLOUD_SERVER, CONF_CLOUD_USER
from .coordinator import Coordinator, Unreachable

PLATFORMS = [Platform.NUMBER, Platform.SELECT, Platform.SENSOR, Platform.SWITCH]

type SandisolarConfigEntry = ConfigEntry[Coordinator]


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """1.1 -> 1.2: the cloud account moved from the options to the entry data."""
    if entry.version > 1:
        return False
    if entry.minor_version < 2:
        keys = (CONF_CLOUD_SERVER, CONF_CLOUD_USER, CONF_CLOUD_PASSWORD_HASH)
        options = {k: v for k, v in entry.options.items() if k not in keys}
        data = dict(entry.data)
        if entry.options.get(CONF_CLOUD_USER) and entry.options.get(CONF_CLOUD_PASSWORD_HASH):
            data.update({k: entry.options[k] for k in keys if k in entry.options})
        hass.config_entries.async_update_entry(entry, data=data, options=options, minor_version=2)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SandisolarConfigEntry) -> bool:
    coordinator = Coordinator(hass, entry)
    await coordinator.async_refresh()
    if not coordinator.last_update_success:
        # With a cloud account the entry starts anyway while the logger is unreachable, so the
        # coordinator keeps polling and can switch the logger's Bluetooth back on; sensors appear
        # with the first successful poll. Without it, Home Assistant retries the setup as usual.
        if not (coordinator.cloud_configured and isinstance(coordinator.last_exception, Unreachable)):
            raise ConfigEntryNotReady(str(coordinator.last_exception)) from coordinator.last_exception
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: SandisolarConfigEntry) -> None:
    """Options or the cloud account changed."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: SandisolarConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
