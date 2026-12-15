from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

import aiohttp
import voluptuous as vol
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .cloud import SERVERS, Cloud, CloudAuthError, CloudError, password_hash
from .const import (
    CONF_ALLOW_WRITES,
    CONF_CLOUD_PASSWORD,
    CONF_CLOUD_PASSWORD_HASH,
    CONF_CLOUD_SERVER,
    CONF_CLOUD_USER,
    CONF_SCAN_INTERVAL,
    DEFAULT_CLOUD_SERVER,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)

# The logger advertises its serial as the Bluetooth name, e.g. WF12345678.
LOGGER_NAME = re.compile(r"[A-Z]{2}[0-9A-Z]{6,14}")


class SandisolarFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1
    MINOR_VERSION = 2

    def __init__(self) -> None:
        self._name: str | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return SandisolarOptionsFlow()

    async def async_step_bluetooth(self, info: BluetoothServiceInfoBleak) -> ConfigFlowResult:
        await self.async_set_unique_id(info.name)
        self._abort_if_unique_id_configured()
        self._name = info.name
        self.context["title_placeholders"] = {"name": info.name}
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title=self._name, data={"logger": self._name})
        self._set_confirm_only()
        return self.async_show_form(step_id="confirm", description_placeholders={"name": self._name})

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            name = user_input["logger"].strip().upper()
            if not LOGGER_NAME.fullmatch(name):
                errors["logger"] = "invalid_name"
            else:
                await self.async_set_unique_id(name)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=name, data={"logger": name})
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required("logger", default=""): str}),
            errors=errors,
        )

    # ---- optional cloud account (stored in entry.data) -------------------------------------------

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Add, change or remove the optional HaiPower account used to switch Bluetooth back on."""
        entry = self._get_reconfigure_entry()
        data = entry.data
        errors: dict[str, str] = {}
        if user_input is not None:
            user = (user_input.get(CONF_CLOUD_USER) or "").strip()
            password = user_input.get(CONF_CLOUD_PASSWORD) or ""
            server = user_input.get(CONF_CLOUD_SERVER, DEFAULT_CLOUD_SERVER)
            if not user:
                cleared = {k: v for k, v in data.items()
                           if k not in (CONF_CLOUD_SERVER, CONF_CLOUD_USER, CONF_CLOUD_PASSWORD_HASH)}
                # The entry's update listener reloads it when the data changes.
                self.hass.config_entries.async_update_entry(entry, data=cleared)
                return self.async_abort(reason="reconfigure_successful")
            # An empty password keeps the saved one, unless the account itself was changed.
            if password:
                pw_hash = password_hash(password)
            elif user == data.get(CONF_CLOUD_USER):
                pw_hash = data.get(CONF_CLOUD_PASSWORD_HASH)
            else:
                pw_hash = None
            if not pw_hash:
                errors[CONF_CLOUD_PASSWORD] = "password_required"
            else:
                errors.update(await _check_cloud(self.hass, server, user, pw_hash))
            if not errors:
                self.hass.config_entries.async_update_entry(entry, data={
                    **data, CONF_CLOUD_SERVER: server, CONF_CLOUD_USER: user, CONF_CLOUD_PASSWORD_HASH: pw_hash})
                return self.async_abort(reason="reconfigure_successful")
        current = user_input or data
        schema = vol.Schema({
            vol.Required(CONF_CLOUD_SERVER, default=current.get(CONF_CLOUD_SERVER, DEFAULT_CLOUD_SERVER)):
                SelectSelector(SelectSelectorConfig(options=list(SERVERS), mode=SelectSelectorMode.DROPDOWN,
                                                    translation_key=CONF_CLOUD_SERVER)),
            vol.Optional(CONF_CLOUD_USER, description={"suggested_value": current.get(CONF_CLOUD_USER, "")}):
                TextSelector(TextSelectorConfig(type=TextSelectorType.TEXT, autocomplete="username")),
            vol.Optional(CONF_CLOUD_PASSWORD):
                TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="current-password")),
        })
        return self.async_show_form(step_id="reconfigure", data_schema=schema, errors=errors)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The cloud rejected the saved password several times: ask for the current one."""
        entry = self._get_reauth_entry()
        data = entry.data
        if not data.get(CONF_CLOUD_USER):  # the account was removed meanwhile
            return self.async_abort(reason="reauth_successful")
        errors: dict[str, str] = {}
        if user_input is not None:
            pw_hash = password_hash(user_input[CONF_CLOUD_PASSWORD])
            errors.update(await _check_cloud(self.hass, data.get(CONF_CLOUD_SERVER, DEFAULT_CLOUD_SERVER),
                                             data.get(CONF_CLOUD_USER, ""), pw_hash))
            if not errors:
                # Unchanged password: no reload needed, cloud checks resume once this flow is closed.
                self.hass.config_entries.async_update_entry(entry, data={**data, CONF_CLOUD_PASSWORD_HASH: pw_hash})
                return self.async_abort(reason="reauth_successful")
        schema = vol.Schema({
            vol.Required(CONF_CLOUD_PASSWORD):
                TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="current-password")),
        })
        return self.async_show_form(step_id="reauth_confirm", data_schema=schema, errors=errors,
                                    description_placeholders={"account": data.get(CONF_CLOUD_USER, "")})


class SandisolarOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        opts = self.config_entry.options
        schema = vol.Schema({
            vol.Required(CONF_SCAN_INTERVAL, default=opts.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)):
                vol.All(vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL)),
            vol.Required(CONF_ALLOW_WRITES, default=opts.get(CONF_ALLOW_WRITES, False)): bool,
        })
        return self.async_show_form(step_id="init", data_schema=schema)


async def _check_cloud(hass: HomeAssistant, server: str, user: str, pw_hash: str) -> dict[str, str]:
    # A separate session for the login cookies; detached afterwards as the helper requires.
    session = async_create_clientsession(hass, auto_cleanup=False)
    try:
        await Cloud(session, server, user, pw_hash).login()
    except CloudAuthError:
        return {"base": "cloud_auth"}
    except (CloudError, aiohttp.ClientError, TimeoutError, ValueError):
        return {"base": "cloud_unreachable"}
    finally:
        session.detach()
    return {}
