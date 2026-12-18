"""Polling coordinator: reads the inverter over Bluetooth, writes allowed settings, optional cloud wake-up."""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from datetime import datetime, timedelta

import aiohttp
from bleak.backends.device import BLEDevice
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
from homeassistant.components import bluetooth
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .cloud import Cloud, CloudAuthError, CloudError
from .const import (
    CONF_ALLOW_WRITES,
    CONF_CLOUD_PASSWORD_HASH,
    CONF_CLOUD_SERVER,
    CONF_CLOUD_USER,
    CONF_SCAN_INTERVAL,
    DEFAULT_CLOUD_SERVER,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .protocol import ModbusException, Reader
from .registers import HOLDING_BLOCKS, INPUT_BLOCKS, decode, identity
from .settings import SETTINGS, SETTINGS_BLOCK, Setting, allowed

_LOGGER = logging.getLogger(__package__)

# Bluetooth links through proxies drop now and then. Keep the last values for
# this many failed polls in a row before the sensors become unavailable.
MAX_MISSED_POLLS = 3
# Cloud: check after this many polls in a row could not reach the logger. Between checks wait
# CLOUD_CHECK_INTERVAL seconds, doubled after each check that did not help (up to CLOUD_MAX_INTERVAL).
CLOUD_AFTER_FAILED_POLLS = 2
CLOUD_CHECK_INTERVAL = 600
CLOUD_MAX_INTERVAL = 3600
CLOUD_CHECK_TIMEOUT = 90
# Pause between writing 0 and 1 when Bluetooth is restarted, so the logger notices the change.
CLOUD_TOGGLE_PAUSE = 15
# Ask the user to re-enter the password only after this many rejected logins in a row
# (a single rejection may be a temporary cloud problem).
CLOUD_AUTH_FAILURES_FOR_REAUTH = 3
# After switching Bluetooth on, poll again once the logger has had time to start advertising.
CLOUD_RETRY_DELAY = 45


class Unreachable(UpdateFailed):
    """The logger is not seen or does not accept a connection (Bluetooth may be off)."""


def _error(key: str, cls: type[HomeAssistantError] = HomeAssistantError, **placeholders: str) -> HomeAssistantError:
    return cls(translation_domain=DOMAIN, translation_key=key, translation_placeholders=placeholders or None)


class Coordinator(DataUpdateCoordinator[dict]):
    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"{DOMAIN} {entry.data['logger']}",
                         update_interval=timedelta(seconds=interval))
        self.logger_name: str = entry.data["logger"]
        self.allow_writes: bool = entry.options.get(CONF_ALLOW_WRITES, False)
        self.identity: dict[str, str | None] = {}
        self.raw_input: dict[int, int] = {}
        self.raw_holding: dict[int, int] = {}
        self.settings: dict[int, int] = {}
        self.settings_unsupported = False
        self.missed_polls = 0
        self._lock = asyncio.Lock()
        # Cloud wake-up state (all of it lives as long as this config entry is loaded).
        self.cloud_status: str | None = None
        self._cloud: Cloud | None = None
        self._unreachable = 0
        self._auth_failures = 0
        self._cloud_checks_without_effect = 0
        self._last_cloud_check: float | None = None
        self._cloud_task: asyncio.Task | None = None
        self._cancel_retry: CALLBACK_TYPE | None = None
        data = entry.data
        self.cloud_configured = bool(data.get(CONF_CLOUD_USER) and data.get(CONF_CLOUD_PASSWORD_HASH))
        if self.cloud_configured:
            # Own session for the vendor login cookies, closed explicitly when the entry unloads
            # (detach() is the helper's way to close it; close() is reserved for the shared session).
            session = async_create_clientsession(hass, auto_cleanup=False)
            entry.async_on_unload(session.detach)
            self._cloud = Cloud(session, data.get(CONF_CLOUD_SERVER, DEFAULT_CLOUD_SERVER),
                                data[CONF_CLOUD_USER], data[CONF_CLOUD_PASSWORD_HASH])
            entry.async_on_unload(self._cancel_cloud_retry)

    # ---- Bluetooth -----------------------------------------------------------------------------

    def _device(self) -> BLEDevice | None:
        for info in bluetooth.async_discovered_service_info(self.hass, connectable=True):
            if info.name == self.logger_name:
                return info.device
        return None

    async def _connect(self) -> BleakClientWithServiceCache:
        device = self._device()
        if device is None:
            raise Unreachable(f"{self.logger_name} not seen by any connectable Bluetooth adapter/proxy")
        try:
            return await establish_connection(BleakClientWithServiceCache, device, self.logger_name, max_attempts=3)
        except Exception as err:  # noqa: BLE001
            raise Unreachable(f"connect: {err}") from err

    @staticmethod
    async def _disconnect(client: BleakClientWithServiceCache) -> None:
        with contextlib.suppress(Exception):
            await client.disconnect()

    async def _async_update_data(self) -> dict:
        try:
            async with self._lock:
                data = await self._fetch()
        except UpdateFailed as err:
            if isinstance(err, Unreachable):
                self._unreachable += 1
                self._maybe_wake_bluetooth()
            self.missed_polls += 1
            if self.data and self.missed_polls <= MAX_MISSED_POLLS:
                _LOGGER.debug("poll %s/%s failed, keeping last values: %s", self.missed_polls, MAX_MISSED_POLLS, err)
                return self.data
            raise
        if self.missed_polls:
            _LOGGER.debug("poll recovered after %s missed", self.missed_polls)
        self.missed_polls = 0
        self._unreachable = 0
        self._cloud_checks_without_effect = 0
        return data

    async def _fetch(self) -> dict:
        client = await self._connect()
        try:
            reader = Reader(client, self.logger_name.encode())
            await reader.start()
            if not self.identity:
                holding: dict[int, int] = {}
                for start, count in HOLDING_BLOCKS:
                    try:
                        for i, v in enumerate(await reader.read(start, count, holding=True)):
                            holding[start + i] = v
                    except (ValueError, TimeoutError) as err:
                        _LOGGER.debug("holding block %s+%s skipped: %s", start, count, err)
                self.identity = identity(holding) if holding else {"model": None}
                self.raw_holding = holding
            if self.allow_writes and not self.settings_unsupported:
                self.settings = await self._read_settings(reader)
            regs: dict[int, int] = {}
            for start, count in INPUT_BLOCKS:
                try:
                    values = await reader.read(start, count)
                except (ValueError, TimeoutError) as err:  # block not supported on this model
                    _LOGGER.debug("block %s+%s skipped: %s", start, count, err)
                    continue
                for i, v in enumerate(values):
                    regs[start + i] = v
            self.raw_input = regs
            return decode(regs)
        except Exception as err:  # noqa: BLE001
            raise UpdateFailed(f"read: {err}") from err
        finally:
            await self._disconnect(client)

    async def _read_settings(self, reader: Reader) -> dict[int, int]:
        start, count = SETTINGS_BLOCK
        try:
            values = await reader.read(start, count, holding=True)
            return {start + i: v for i, v in enumerate(values)}
        except TimeoutError:
            if self.settings:
                # Read before: a dropped reply (common through proxies). Keep the values, retry next poll.
                _LOGGER.debug("settings block not answered this time; keeping the last values")
                return self.settings
            # Never answered: a model without these registers. Stop asking, so polling stays fast.
            _LOGGER.debug("settings block not answered; settings are not available on this model")
            self.settings_unsupported = True
            return {}
        except ValueError as err:
            # Some models refuse the whole block; read the listed registers one by one instead.
            _LOGGER.debug("settings block refused (%s), reading one by one", err)
        settings: dict[int, int] = {}
        for item in SETTINGS:
            try:
                (settings[item.addr],) = await reader.read(item.addr, 1, holding=True)
            except ValueError:
                continue  # not supported by this model: its entity is not created
            except TimeoutError:
                break
        return settings

    async def async_write_setting(self, setting: Setting, raw: int) -> None:
        """Write one setting over Bluetooth, read it back and refresh the entities."""
        if not self.allow_writes:
            raise _error("writes_disabled", ServiceValidationError)
        if not setting.valid(raw):
            raise _error("out_of_range", ServiceValidationError, setting=setting.key, value=str(raw))
        async with self._lock:
            try:
                client = await self._connect()
            except UpdateFailed as err:
                raise _error("not_reachable", logger=self.logger_name) from err
            try:
                reader = Reader(client, self.logger_name.encode())
                await reader.start()
                if not allowed(setting.addr, raw):  # final guard right before sending
                    raise _error("out_of_range", ServiceValidationError, setting=setting.key, value=str(raw))
                try:
                    await reader.write(setting.addr, raw)
                except ModbusException as err:
                    # The inverter refused the value, e.g. above this model's limit.
                    raise _error("refused", setting=setting.key, value=str(raw)) from err
                (back,) = await reader.read(setting.addr, 1, holding=True)
            except HomeAssistantError:
                raise
            except TimeoutError as err:
                # No answer: the change may or may not have been applied; the next poll shows the value.
                raise _error("write_failed", setting=setting.key, error="no answer") from err
            except Exception as err:  # noqa: BLE001
                raise _error("write_failed", setting=setting.key, error=str(err)) from err
            finally:
                await self._disconnect(client)
        self.settings[setting.addr] = back
        self.async_update_listeners()
        if back != raw:
            raise _error("not_kept", setting=setting.key, value=str(raw), actual=str(back))
        _LOGGER.debug("%s set to %s (register %s)", setting.key, raw, setting.addr)

    # ---- cloud ---------------------------------------------------------------------------------

    def _maybe_wake_bluetooth(self) -> None:
        """Start a cloud check in the background; the poll result never waits for the cloud."""
        if self._cloud is None or self._unreachable < CLOUD_AFTER_FAILED_POLLS:
            return
        if self._cloud_task and not self._cloud_task.done():
            return
        if any(self.config_entry.async_get_active_flows(self.hass, {SOURCE_REAUTH})):
            return  # waiting for the user to re-enter the password
        interval = min(CLOUD_CHECK_INTERVAL * 2 ** self._cloud_checks_without_effect, CLOUD_MAX_INTERVAL)
        now = time.monotonic()
        if self._last_cloud_check is not None and now - self._last_cloud_check < interval:
            return
        self._last_cloud_check = now
        self._cloud_task = self.config_entry.async_create_background_task(
            self.hass, self._wake_bluetooth(self._cloud), f"{DOMAIN} {self.logger_name} cloud Bluetooth check")

    async def _wake_bluetooth(self, cloud: Cloud) -> None:
        try:
            async with asyncio.timeout(CLOUD_CHECK_TIMEOUT):
                await cloud.login()
                self._auth_failures = 0
                addr, value = await cloud.bluetooth_register(self.logger_name)
                if value & 0xFF:
                    # The flag says "on", yet the logger cannot be reached: either it is out of range, or
                    # it stopped Bluetooth by itself and kept the flag. Restart Bluetooth with the 0 -> 1
                    # change the logger reacts to (harmless when it was only out of range).
                    await cloud.write_bluetooth(self.logger_name, addr, 0)
                    await asyncio.sleep(CLOUD_TOGGLE_PAUSE)
                    status = "bluetooth_restarted"
                else:
                    status = "bluetooth_enabled"
                await cloud.write_bluetooth(self.logger_name, addr, 1)
        except CloudAuthError as err:
            self.cloud_status = "auth_failed"
            self._auth_failures += 1
            self._cloud_checks_without_effect += 1
            _LOGGER.debug("%s: cloud login rejected (%s/%s): %s", self.logger_name, self._auth_failures,
                          CLOUD_AUTH_FAILURES_FOR_REAUTH, err)
            if self._auth_failures >= CLOUD_AUTH_FAILURES_FOR_REAUTH:
                # No more attempts with this password (the account could get locked) until it is re-entered.
                self._auth_failures = 0
                self.config_entry.async_start_reauth(self.hass)
            return
        except (CloudError, aiohttp.ClientError, TimeoutError, ValueError, AttributeError, TypeError,
                KeyError) as err:
            self.cloud_status = "unavailable"
            self._cloud_checks_without_effect += 1
            _LOGGER.debug("%s: could not check Bluetooth through the cloud: %s", self.logger_name, err)
            return
        self.cloud_status = status
        # Counts as "did not help" until a poll succeeds (which resets it), so a logger that stays away
        # is not woken every 10 minutes forever.
        self._cloud_checks_without_effect += 1
        _LOGGER.debug("%s: Bluetooth switched on through the cloud (%s)", self.logger_name, status)
        self._cancel_cloud_retry()
        self._cancel_retry = async_call_later(self.hass, CLOUD_RETRY_DELAY, self._retry_after_wake)

    @callback
    def _retry_after_wake(self, _now: datetime) -> None:
        self._cancel_retry = None
        self.config_entry.async_create_background_task(
            self.hass, self.async_request_refresh(), f"{DOMAIN} {self.logger_name} refresh after wake-up")

    @callback
    def _cancel_cloud_retry(self) -> None:
        if self._cancel_retry:
            self._cancel_retry()
            self._cancel_retry = None
